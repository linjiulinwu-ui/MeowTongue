"""Systematic two-check code over the 64-symbol cat alphabet."""
from collections.abc import Iterable, Sequence

POLYNOMIAL = 0b1000011
STRIDE = 6
BLOCK_DATA = 48
CHECKS = 2


def _mul(left: int, right: int) -> int:
    product = 0
    while right:
        if right & 1:
            product ^= left
        right >>= 1
        left <<= 1
        if left & 64:
            left ^= POLYNOMIAL
    return product


_PRODUCT = tuple(tuple(_mul(a, b) for b in range(64)) for a in range(64))
_INVERSE = tuple(row.index(1) if index else 0 for index, row in enumerate(_PRODUCT))


def _divide(value: int, divisor: int) -> int:
    return _PRODUCT[value][_INVERSE[divisor]]


def _columns(count: int) -> list[tuple[int, int]]:
    # The last two columns correspond to the two transmitted check values.
    return [(1, row) for row in range(1, count + 1)] + [(1, 0), (0, 1)]


def _syndromes(symbols: Sequence[int | None], columns: Sequence[tuple[int, int]]) -> tuple[int, int]:
    first = second = 0
    for symbol, (a, b) in zip(symbols, columns, strict=True):
        if symbol is not None:
            first ^= _PRODUCT[a][symbol]
            second ^= _PRODUCT[b][symbol]
    return first, second


def protect_group(symbols: Sequence[int]) -> list[int]:
    plain = list(symbols)
    return [*plain, *_syndromes(plain, _columns(len(plain))[:-CHECKS])]


def _single(first: int, second: int, a: int, b: int) -> int | None:
    value = _divide(first, a) if a else _divide(second, b)
    if _PRODUCT[a][value] == first and _PRODUCT[b][value] == second:
        return value
    return None


def recover_group(symbols: Sequence[int | None]) -> list[int]:
    """Recover two known erasures or one unlocated error in a group."""
    values = list(symbols)
    count = len(values) - CHECKS
    columns = _columns(count)
    first, second = _syndromes(values, columns)
    missing = [index for index, item in enumerate(values) if item is None]
    if len(missing) > CHECKS:
        raise ValueError("too many erased meows in a correction group")
    if len(missing) == 2:
        left, right = missing
        a, b = columns[left]
        c, d = columns[right]
        determinant = _PRODUCT[a][d] ^ _PRODUCT[b][c]
        values[left] = _divide(_PRODUCT[d][first] ^ _PRODUCT[c][second], determinant)
        values[right] = _divide(_PRODUCT[b][first] ^ _PRODUCT[a][second], determinant)
    elif missing:
        index = missing[0]
        value = _single(first, second, *columns[index])
        if value is None:
            raise ValueError("inconsistent meow parity")
        values[index] = value
    elif first or second:
        for index, column in enumerate(columns):
            error = _single(first, second, *column)
            if error is not None:
                values[index] ^= error
                break
        else:
            raise ValueError("unrecognized meow parity error")
    return [int(value) for value in values[:count]]


def _block_counts(count: int) -> Iterable[int]:
    return (min(BLOCK_DATA, count - block) for block in range(0, count, BLOCK_DATA))


def protected_length(count: int) -> int:
    return count + CHECKS * sum(min(STRIDE, n) for n in _block_counts(count))


def protect_payload(symbols: Sequence[int]) -> list[int]:
    result = []
    start = 0
    for size in _block_counts(len(symbols)):
        block = symbols[start:start + size]
        columns = min(STRIDE, size)
        parity = [protect_group(block[column::columns])[-CHECKS:] for column in range(columns)]
        result.extend(block)
        result.extend(symbol for row in zip(*parity, strict=True) for symbol in row)
        start += size
    return result


def recover_payload(symbols: Sequence[int | None], count: int) -> list[int]:
    result = []
    start = 0
    for size in _block_counts(count):
        columns = min(STRIDE, size)
        data = symbols[start:start + size]
        checks = symbols[start + size:start + size + CHECKS * columns]
        recovered = [0] * size
        for column in range(columns):
            recovered[column::columns] = recover_group([*data[column::columns], *checks[column::columns]])
        result.extend(recovered)
        start += size + CHECKS * columns
    return result
