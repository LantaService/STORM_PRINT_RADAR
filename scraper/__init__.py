"""
STORM PRINT RADAR - Scraper & Data Engine Package
Zero-Stub B2B Russian Printing Tech, Consumables & ZIP Sources Matrix
"""

from .suppliers_db import SUPPLIERS, INITIAL_CATALOG, SUPPLIERS_MAP
from .engine import RadarEngine

__all__ = ["SUPPLIERS", "INITIAL_CATALOG", "SUPPLIERS_MAP", "RadarEngine"]
