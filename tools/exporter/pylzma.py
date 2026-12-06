# Minimal pylzma shim so Dagor-Asset-Explorer's parse modules import
# without a compiled pylzma. War Thunder LZMA blocks (method 0x20) are raw
# LZMA streams with the 5-byte properties header; Python's lzma module can
# handle the "alone" container, and for the raw case we rebuild a container.
import lzma as _lzma


def decompress(data):
    try:
        return _lzma.decompress(data)
    except Exception:
        # raw LZMA: 5 properties bytes + 8 bytes uncompressed size (legacy)
        props = data[:5]
        body = data[13:]
        filt = _lzma._decode_filter_properties(_lzma.FILTER_LZMA1, props)
        dec = _lzma.LZMADecompressor(format=_lzma.FORMAT_RAW, filters=[filt])
        return dec.decompress(body)


def compress(data, level=5):
    return _lzma.compress(data)
