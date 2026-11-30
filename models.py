"""Предметна область: ієрархія подій, майданчики, квитки."""
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timedelta

FMT = "%Y-%m-%d %H:%M"


class AppError(Exception): pass
class ValidationError(AppError): pass
class DataFileError(AppError): pass
class EventNotFoundError(AppError): pass
class SeatTakenError(AppError): pass


class Discountable(ABC):
    """Інтерфейс пільгових квитків."""
    @abstractmethod
    def discount_rate(self, category: str) -> float: ...


class Ticket:
    __slots__ = ("seat", "buyer", "price")

    def __init__(self, seat: int, buyer: str, price: float):
        self.seat, self.buyer, self.price = seat, buyer, price


class Venue:
    def __init__(self, name: str, seats: int):
        if not name.strip():
            raise ValidationError("Назва майданчика порожня")
        if int(seats) <= 0:
            raise ValidationError("Кількість місць має бути додатною")
        self.name, self.seats = name.strip(), int(seats)


class Event(Discountable, ABC):
    """Абстрактна подія. Володіє квитками (композиція)."""
    kind = "Event"

    def __init__(self, name, venue: Venue, start: datetime, duration: int, base_price: float):
        self.name, self.venue, self.start = name.strip(), venue, start
        self.duration, self.base_price = int(duration), float(base_price)
        self.tickets: dict[int, Ticket] = {}
        self.lock = threading.Lock()

    @property
    def end(self): return self.start + timedelta(minutes=self.duration)
    @property
    def free(self): return self.venue.seats - len(self.tickets)

    @abstractmethod
    def ticket_price(self, seat: int) -> float: ...

    def discount_rate(self, category: str) -> float:
        return {"student": 0.5, "child": 0.5, "pensioner": 0.3}.get(category, 0.0)

    def validate(self, check_past=True):
        if not self.name: raise ValidationError("Назва події порожня")
        if self.duration <= 0: raise ValidationError("Тривалість має бути додатною")
        if self.base_price <= 0: raise ValidationError("Ціна має бути додатною")
        if check_past and self.start < datetime.now():
            raise ValidationError("Подія не може бути в минулому")

    def sell(self, seat: int, buyer: str, category: str = "") -> Ticket:
        """Потокобезпечний продаж: перевірка і запис під одним Lock."""
        with self.lock:
            if not 1 <= seat <= self.venue.seats:
                raise ValidationError(f"Місця {seat} немає в залі (1..{self.venue.seats})")
            if seat in self.tickets:
                raise SeatTakenError(f"Місце {seat} на «{self.name}» вже продано")
            price = round(self.ticket_price(seat) * (1 - self.discount_rate(category)), 2)
            if price <= 0: raise ValidationError("Ціна має бути додатною")
            t = self.tickets[seat] = Ticket(seat, buyer, price)
            return t

    def revenue(self): return round(sum(t.price for t in list(self.tickets.values())), 2)


class Concert(Event):
    kind = "Concert"
    def ticket_price(self, seat):  # перші 10% місць - VIP
        return self.base_price * (2.0 if seat <= self.venue.seats * 0.1 else 1.0)


class TheaterShow(Event):
    kind = "TheaterShow"
    def ticket_price(self, seat):  # партер (перші 30%) дорожчий
        return self.base_price * (1.4 if seat <= self.venue.seats * 0.3 else 1.0)


class SportMatch(Event):
    kind = "SportMatch"
    def ticket_price(self, seat):  # центральна трибуна
        return self.base_price * (1.25 if self.venue.seats * 0.3 < seat <= self.venue.seats * 0.7 else 1.0)


EVENT_TYPES = {c.kind: c for c in (Concert, TheaterShow, SportMatch)}
