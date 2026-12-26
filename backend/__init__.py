"""TrustRAG Pro backend package."""
import os
import sys

# On Windows environments with Smart App Control / WDAC blocking unsigned .pyd files,
# use SQLAlchemy's pure-Python implementation when not explicitly configured.
if sys.platform == "win32":
    os.environ.setdefault("DISABLE_SQLALCHEMY_CEXT", "1")
