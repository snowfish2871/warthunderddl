"""Minimal PyQt5 stand-in for headless use of Dagor-Asset-Explorer parsing.

The upstream project imports PyQt5 in util/misc.py and util/terminable.py even
when only the parser is used. This stub provides the tiny surface those modules
touch, so model export works without a 70 MB Qt installation.
"""
