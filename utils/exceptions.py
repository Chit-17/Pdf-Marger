
class PDFMergeError(Exception):
    """Base exception for PDF merging operations."""


class PDFValidationError(PDFMergeError):
    """Raised when a PDF is invalid or corrupted."""


class PDFEncryptionError(PDFMergeError):
    """Raised when a PDF cannot be decrypted."""


class PDFOutputError(PDFMergeError):
    """Raised when the output PDF cannot be saved."""


class PDFPreviewError(Exception):
    """Base exception for PDF preview and rendering operations."""


class PDFDocumentError(PDFPreviewError):
    """Raised when a PDF document cannot be opened or is corrupted."""


class PDFPasswordRequiredError(PDFPreviewError):
    """Raised when an encrypted PDF requires a password."""


class PDFPasswordIncorrectError(PDFPreviewError):
    """Raised when a supplied password cannot decrypt a PDF."""


class PDFPageError(PDFPreviewError):
    """Raised when an invalid page index is requested."""


class PDFRenderError(PDFPreviewError):
    """Raised when a PDF page cannot be rendered."""
