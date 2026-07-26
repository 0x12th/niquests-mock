class _Any:
    __slots__ = ()

    def __eq__(self, _other: object) -> bool:
        return True

    def __repr__(self) -> str:
        return "ANY"


ANY = _Any()
