from datetime import date
from typing import Protocol


class Clock(Protocol):
    def today(self) -> date: ...


class LocalClock:
    def today(self) -> date:
        return date.today()


class Geocoder(Protocol):
    def reverse(self, latitude: float, longitude: float) -> str | None: ...


class OfflineGeocoder:
    def reverse(self, latitude: float, longitude: float) -> None:
        return None
