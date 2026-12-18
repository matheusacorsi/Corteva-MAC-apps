"""Formatação de números em português (vírgula decimal)."""

import math


def fmt_num(x, digits: int = 2) -> str:
    if x is None or not isinstance(x, (int, float)) or not math.isfinite(x):
        return "–"
    return f"{x:.{digits}f}".replace(".", ",")


def fmt_val(x: float) -> str:
    """Valor de limite: inteiro sem casas decimais; senão 2 casas."""
    return str(int(x)) if float(x).is_integer() else fmt_num(x, 2)
