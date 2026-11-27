"""datacleaning: reusable cleaning pipeline for messy retail order data."""

from .cleaning import CleaningResult, clean_dataframe
from .generate import generate

__all__ = ["CleaningResult", "clean_dataframe", "generate"]
__version__ = "1.0.0"
