"""
Document Service - Business logic for document management
"""

import asyncio
import os
import uuid
import tempfile
from typing import Optional, List, Dict, Any
from datetime import datetime
from pathlib import Path
from fastapi import UploadFile, HTTPException

from app.models.document import Document
from app.pdfReader.extract_pdf import extract_text_from_document, prepare_text_for_llm
from app.db.base import MongoDataStore
from app.core.config import get_settings

# FR-DOC-03: below this many characters a file counts as having no extractable text
MIN_EXTRACTED_CHARS = 10
MAX_STORED_CHARS = 500000  # cap for stored text (and for stored per-page text)
NO_TEXT_MESSAGE = (
    "No readable text found. This looks like a scanned or image-only file. "
    "Upload a text-based PDF/PPTX instead."
)


class NoExtractableTextError(Exception):
    """Raised when a document yields no usable text (e.g. a scanned PDF)."""


class DocumentService:
    """Service for document upload, storage, and processing."""
    
    # Allowed file extensions
    ALLOWED_EXTENSIONS = {".pdf", ".pptx"}

    @property
    def max_file_size(self) -> int:
        """Upload limit in bytes, from settings.DOCUMENT_MAX_UPLOAD_MB."""
        return get_settings().DOCUMENT_MAX_UPLOAD_MB * 1024 * 1024
    
    def __init__(self, data_store: MongoDataStore):
        # Works with any IDataStore (MongoDB/GridFS or the in-memory store)
        self.data_store = data_store
        self.upload_dir = Path("uploads")
        self.upload_dir.mkdir(exist_ok=True)
    
    async def upload_document(
        self, 
        user_id: str, 
        file: UploadFile
    ) -> Document:
        """
        Upload and store a document.
        
        Args:
            user_id: User uploading the document
            file: Uploaded file
            
        Returns:
            Created document object
            
        Raises:
            HTTPException: If file validation fails
        """
        # Validate file & sanitize filename against Path Traversal
        if not file.filename:
            raise HTTPException(status_code=400, detail="No filename provided")
        
        # Sanitize filename (strips path components like ../../)
        safe_filename = Path(file.filename).name
        file_ext = Path(safe_filename).suffix.lower()
        if file_ext not in self.ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400, 
                detail=f"File type not allowed. Allowed types: {', '.join(self.ALLOWED_EXTENSIONS)}"
            )
        
        # Read file content
        file_content = await file.read()
        file_size = len(file_content)
        
        if file_size > self.max_file_size:
            raise HTTPException(
                status_code=400, 
                detail=f"File too large. Maximum size: {self.max_file_size // (1024*1024)} MB"
            )
        
        if file_size == 0:
            raise HTTPException(status_code=400, detail="Empty file")
        
        # Generate unique document ID
        doc_id = f"doc_{uuid.uuid4().hex[:12]}"
        
        # Save the file bytes (GridFS on MongoDB, memory otherwise)
        gridfs_id = await self.data_store.store_document_file(
            safe_filename,
            file_content,
            {
                "doc_id": doc_id,
                "user_id": user_id,
                "file_type": file_ext[1:],
                "content_type": file.content_type,
                "upload_date": datetime.now()
            }
        )
        
        # Create document record
        document = Document(
            id=doc_id,
            user_id=user_id,
            filename=safe_filename,
            file_type=file_ext[1:],  # Remove the dot
            file_size=file_size,
            file_path=None,  # Not using filesystem anymore
            gridfs_id=gridfs_id,  # id of the stored file
            processing_status="pending",
            created_at=datetime.now()
        )
        
        # Store in database
        await self.data_store.add_document(document.model_dump())
        
        # Start background processing (in production, use background tasks)
        try:
            await self._process_document(doc_id, gridfs_id)
        except Exception as e:
            print(f"Error processing document {doc_id}: {e}")
            # Don't fail the upload if processing fails
        
        return document
    
    async def _process_document(self, doc_id: str, gridfs_id):
        """
        Process document to extract text (background task).
        Optimized for large files with streaming and proper file type detection.
        
        Args:
            doc_id: Document ID
            gridfs_id: GridFS file ID
        """
        temp_file_path = None
        try:
            # Update status to processing
            await self.data_store.update_document(doc_id, {"processing_status": "processing"})
            
            # Get document info to determine file type
            doc_info = await self.data_store.get_document(doc_id)
            if not doc_info:
                raise Exception(f"Document {doc_id} not found")
            
            file_type = doc_info.get('file_type', 'pdf')
            file_suffix = f".{file_type}"
            
            print(f"Processing document {doc_id}: {doc_info.get('filename')}")
            print(f"File type: {file_type}, Size: {doc_info.get('file_size', 0)} bytes")
            
            # Read the stored file and write it to a temp file with the right extension
            file_bytes = await self.data_store.read_document_file(gridfs_id)
            if file_bytes is None:
                raise Exception(f"Stored file for document {doc_id} not found")

            with tempfile.NamedTemporaryFile(delete=False, suffix=file_suffix) as temp_file:
                temp_file.write(file_bytes)
                temp_file_path = temp_file.name
                print(f"Wrote {len(file_bytes)} bytes to {temp_file_path}")
            del file_bytes
            
            # Extract text with progress reporting every 20 pages/slides
            print(f"Starting text extraction...")
            pages: List[str] = []
            # Run in a worker thread: OCR of scanned pages takes seconds per page and
            # must not block the event loop (the whole API) while it runs.
            extracted_text = await asyncio.to_thread(
                extract_text_from_document, temp_file_path, purngre=20, pages_out=pages
            )
            
            # FR-DOC-03: a scanned/image-only file yields no text -> Failed, not Completed
            if len((extracted_text or "").strip()) < MIN_EXTRACTED_CHARS:
                raise NoExtractableTextError(NO_TEXT_MESSAGE)
            
            # Count pages/slides (rough estimate from extracted text)
            page_count = len(extracted_text.split("---")) if "---" in extracted_text else None
            
            print(f"Extraction complete!")
            print(f"Total characters extracted: {len(extracted_text)}")
            print(f"Estimated pages/slides: {page_count}")
            
            # Store more text for large documents (500k chars = ~250 pages)
            stored_text = extracted_text[:500000] if len(extracted_text) > 500000 else extracted_text
            
            if len(extracted_text) > 500000:
                print(f"Warning: Text truncated from {len(extracted_text)} to 500000 chars for storage")
            
            # Keep per-page text (same total cap) so answers can cite page numbers (S5)
            stored_pages: List[str] = []
            used_chars = 0
            for page_text in pages:
                used_chars += len(page_text)
                if used_chars > MAX_STORED_CHARS:
                    break
                stored_pages.append(page_text)

            # Update document with extracted text
            await self.data_store.update_document(
                doc_id,
                {
                    "extracted_text": stored_text,
                    "page_texts": stored_pages or None,
                    "page_count": page_count,
                    "processing_status": "completed",
                    "processed_at": datetime.now(),
                    "metadata.extraction_stats": {
                        "total_chars": len(extracted_text),
                        "stored_chars": len(stored_text),
                        "truncated": len(extracted_text) > 500000
                    }
                }
            )
            
        except Exception as e:
            error_msg = str(e)
            print(f"\n❌ Error processing document {doc_id}: {error_msg}")
            print(f"Error type: {type(e).__name__}")
            
            import traceback
            traceback.print_exc()
            
            # Mark as failed with detailed error info
            await self.data_store.update_document(
                doc_id,
                {
                    "processing_status": "failed",
                    "metadata.error": error_msg,
                    "metadata.error_type": type(e).__name__,
                    "processed_at": datetime.now()
                }
            )
        finally:
            # Clean up temporary file
            if temp_file_path and os.path.exists(temp_file_path):
                try:
                    os.unlink(temp_file_path)
                    print(f"Cleaned up temp file: {temp_file_path}")
                except Exception as cleanup_error:
                    print(f"Warning: Could not delete temp file {temp_file_path}: {cleanup_error}")
    
    async def get_user_documents(self, user_id: str) -> List[Document]:
        """
        Get all documents for a user.
        
        Args:
            user_id: User ID
            
        Returns:
            List of documents
        """
        documents = await self.data_store.list_documents(user_id, limit=100)
        return [Document(**doc) for doc in documents]
    
    async def get_document(self, doc_id: str, user_id: str) -> Optional[Document]:
        """
        Get a specific document.
        
        Args:
            doc_id: Document ID
            user_id: User ID (for access control)
            
        Returns:
            Document if found and belongs to user, None otherwise
        """
        doc_data = await self.data_store.get_document(doc_id, user_id)
        if doc_data:
            return Document(**doc_data)
        return None
    
    async def delete_document(self, doc_id: str, user_id: str) -> bool:
        """
        Delete a document.
        
        Args:
            doc_id: Document ID
            user_id: User ID (for access control)
            
        Returns:
            True if deleted, False if not found
        """
        # Get document to delete file
        document = await self.get_document(doc_id, user_id)
        if not document:
            return False
        
        # Delete the stored file
        try:
            if document.gridfs_id:
                await self.data_store.delete_document_file(document.gridfs_id)
            # Also delete old filesystem files if they exist (for backward compatibility)
            elif document.file_path:
                file_path = Path(document.file_path)
                if file_path.exists():
                    file_path.unlink()
        except Exception as e:
            print(f"Error deleting file: {e}")
        
        # Delete from database
        return await self.data_store.delete_document(doc_id, user_id)
    
    async def get_document_file(self, doc_id: str, user_id: str) -> Optional[bytes]:
        """
        Get document file content from GridFS or filesystem (backward compatibility).
        
        Args:
            doc_id: Document ID
            user_id: User ID (for access control)
            
        Returns:
            File content as bytes, or None if not found
        """
        document = await self.get_document(doc_id, user_id)
        if not document:
            return None
        
        # Try the data store first (GridFS or memory)
        if document.gridfs_id:
            content = await self.data_store.read_document_file(document.gridfs_id)
            if content is not None:
                return content
            print(f"Stored file {document.gridfs_id} not found for document {doc_id}")
        
        # Fallback to filesystem (old method, backward compatibility)
        if document.file_path:
            try:
                file_path = Path(document.file_path)
                if file_path.exists():
                    with open(file_path, "rb") as f:
                        return f.read()
            except Exception as e:
                print(f"Error retrieving file from filesystem: {e}")
        
        return None
    
    async def get_document_passages(
        self, doc_id: str, user_id: str, chunk_size: int = 4000
    ) -> List[Dict[str, Any]]:
        """
        Text passages with their page/slide number: [{"page": 3, "text": "..."}].

        Documents processed before S5 have no per-page text; their passages come from
        the whole text with ``page`` = None (answers then cite the document only).
        """
        document = await self.get_document(doc_id, user_id)
        if not document:
            return []
        if document.page_texts:
            passages: List[Dict[str, Any]] = []
            for number, text in enumerate(document.page_texts, start=1):
                if not text.strip():
                    continue
                for chunk in prepare_text_for_llm(text, chunk_size):
                    passages.append({"page": number, "text": chunk})
            return passages
        if not document.extracted_text:
            return []
        return [
            {"page": None, "text": chunk}
            for chunk in prepare_text_for_llm(document.extracted_text, chunk_size)
        ]

    async def get_document_text_chunks(self, doc_id: str, user_id: str, chunk_size: int = 4000) -> List[str]:
        """
        Get document text split into chunks for LLM processing.
        
        Args:
            doc_id: Document ID
            user_id: User ID
            chunk_size: Maximum characters per chunk
            
        Returns:
            List of text chunks
        """
        document = await self.get_document(doc_id, user_id)
        if not document or not document.extracted_text:
            return []
        
        return prepare_text_for_llm(document.extracted_text, chunk_size)
