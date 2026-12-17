import re


def plain(text) -> str:
    """Document text is untrusted: escape it so it can't add links, images or formatting."""
    return re.sub(r"([\\`*_{}\[\]()<>#+\-.!|$~:&])", r"\\\1", str(text)).replace("\n", " ")
