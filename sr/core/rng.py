"""PRNG com semente (mulberry32), idêntico a src/core/rng.ts: mesma semente → mesma sequência → mesma randomização."""

M32 = 0xFFFFFFFF


def _imul(a: int, b: int) -> int:
    return (a * b) & M32


class Rng:
    __slots__ = ("s",)

    def __init__(self, seed: int):
        s = int(seed) & M32
        self.s = s or 0x9E3779B9

    @property
    def state(self) -> int:
        return self.s

    @staticmethod
    def from_state(state: int) -> "Rng":
        r = Rng(1)
        r.s = int(state) & M32
        return r

    def next(self) -> float:
        """Uniforme em [0, 1)."""
        t = self.s = (self.s + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return (t ^ (t >> 14)) / 4294967296

    def int(self, n: int) -> int:
        """Inteiro em [0, n)."""
        t = self.s = (self.s + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return int((t ^ (t >> 14)) / 4294967296 * n)

    def shuffle(self, a: list) -> list:
        """Embaralha in-place (Fisher–Yates), mesma ordem de sorteios da versão TS."""
        for i in range(len(a) - 1, 0, -1):
            j = self.int(i + 1)
            a[i], a[j] = a[j], a[i]
        return a
