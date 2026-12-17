"""Code 128 barcode encoder (subsets B and C, automatic switching).

Returns a list of module widths that alternate bar / space, starting with a bar.
No third-party dependencies.
"""
from __future__ import annotations

PATTERNS = [
    "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312",
    "132212", "221213", "221312", "231212", "112232", "122132", "122231", "113222",
    "123122", "123221", "223211", "221132", "221231", "213212", "223112", "312131",
    "311222", "321122", "321221", "312212", "322112", "322211", "212123", "212321",
    "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
    "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121",
    "313121", "211331", "231131", "213113", "213311", "213131", "311123", "311321",
    "331121", "312113", "312311", "332111", "314111", "221411", "431111", "111224",
    "111422", "121124", "121421", "141122", "141221", "112214", "112412", "122114",
    "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
    "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112",
    "421211", "212141", "214121", "412121", "111143", "111341", "131141", "114113",
    "114311", "411113", "411311", "113141", "114131", "311141", "411131", "211412",
    "211214", "211232", "2331112",
]
START_B, START_C = 104, 105
CODE_B, CODE_C = 100, 99
STOP = 106


def _digit_run(text: str, i: int) -> int:
    n = 0
    while i + n < len(text) and text[i + n].isdigit():
        n += 1
    return n


def _clean(text: str) -> str:
    # Subset B covers printable ASCII 32..127; replace anything else.
    return "".join(c if 32 <= ord(c) <= 127 else "?" for c in text)


def encode_values(text: str) -> list[int]:
    """Return the symbol values (start, data, checksum, stop) for text."""
    text = _clean(text)
    if not text:
        raise ValueError("Cannot encode an empty barcode")
    values: list[int] = []
    i = 0
    run = _digit_run(text, 0)
    if run == len(text) and run >= 2 or run >= 4:
        mode = "C"
        values.append(START_C)
    else:
        mode = "B"
        values.append(START_B)
    while i < len(text):
        if mode == "C":
            run = _digit_run(text, i)
            if run >= 2:
                values.append(int(text[i:i + 2]))
                i += 2
                continue
            values.append(CODE_B)
            mode = "B"
            continue
        run = _digit_run(text, i)
        at_end = i + run == len(text)
        if run >= 6 or (at_end and run >= 4):
            if run % 2:  # odd run: emit one digit in B first
                values.append(ord(text[i]) - 32)
                i += 1
            values.append(CODE_C)
            mode = "C"
            continue
        values.append(ord(text[i]) - 32)
        i += 1
    checksum = values[0]
    for pos, v in enumerate(values[1:], start=1):
        checksum += pos * v
    values.append(checksum % 103)
    values.append(STOP)
    return values


def encode(text: str) -> list[int]:
    """Return module widths (bar, space, bar, ...) for text, without quiet zones."""
    widths: list[int] = []
    for v in encode_values(text):
        widths.extend(int(c) for c in PATTERNS[v])
    return widths


def total_modules(text: str) -> int:
    return sum(encode(text))
