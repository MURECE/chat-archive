"""chatarchive: one searchable archive from ChatGPT, Claude and DeepSeek chat exports."""
from .model import Conversation, Message
from .parsers import UnknownFormat, detect, load_file
from .search import Index

__all__ = ["Conversation", "Message", "UnknownFormat", "detect", "load_file", "Index"]
__version__ = "0.1.0"
