"""Сховище, JSON/XML, пошук накладок, виручка, логування."""
import json, logging
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from models import *

logging.basicConfig(filename="tickets.log", level=logging.INFO, encoding="utf-8",
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tickets")


class Repository:
    def __init__(self):
        self.venues: dict[str, Venue] = {}
        self.events: dict[str, Event] = {}

    # ---- CRUD ----
    def add_venue(self, name, seats):
        v = Venue(name, seats); self.venues[v.name] = v; log.info("venue added %s", v.name); return v

    def delete_venue(self, name):
        if any(e.venue.name == name for e in self.events.values()):
            raise ValidationError("Майданчик використовується подіями")
        self.venues.pop(name, None)

    def add_event(self, kind, name, venue, start, duration, price, check_past=True):
        if venue not in self.venues: raise ValidationError(f"Майданчика «{venue}» не існує")
        if isinstance(start, str):
            try: start = datetime.strptime(start, FMT)
            except ValueError: raise ValidationError(f"Дата має бути у форматі {FMT}")
        try: ev = EVENT_TYPES[kind](name, self.venues[venue], start, duration, price)
        except (KeyError, ValueError): raise ValidationError("Некоректний тип/число")
        ev.validate(check_past)
        self.events[ev.name] = ev; log.info("event added %s", ev.name); return ev

    def get(self, name) -> Event:
        try: return self.events[name]
        except KeyError:
            log.error("event not found %s", name); raise EventNotFoundError(f"Подію «{name}» не знайдено")

    def delete_event(self, name): self.get(name); del self.events[name]; log.info("event deleted %s", name)

    def sell(self, name, seat, buyer, category=""):
        try:
            t = self.get(name).sell(int(seat), buyer, category)
            log.info("sold %s seat %s", name, seat); return t
        except AppError as e:
            log.warning("sell failed: %s", e); raise

    def refund(self, name, seat):
        if self.get(name).tickets.pop(int(seat), None) is None:
            raise ValidationError("Такого квитка немає")

    # ---- фільтри ----
    def query(self, text="", kind="", venue="", day="", sort="time"):
        res = [e for e in self.events.values()
               if text.lower() in e.name.lower() and (not kind or e.kind == kind)
               and (not venue or e.venue.name == venue)
               and (not day or e.start.strftime("%Y-%m-%d") == day)]
        return sorted(res, key=(lambda e: e.start) if sort == "time" else (lambda e: -e.free))

    # ---- JSON ----
    def load(self, path, progress=None):
        try:
            with open(path, encoding="utf-8") as f: d = json.load(f)
            venues = [Venue(v["name"], v["seats"]) for v in d["venues"]]
            self.venues = {v.name: v for v in venues}; self.events = {}
            for e in d["events"]:
                self.add_event(e["type"], e["name"], e["venue"], e["start"], e["duration"],
                               e["base_price"], check_past=False)
            tickets, n = d["tickets"], len(d["tickets"])
            for i, t in enumerate(tickets):
                ev = self.get(t["event"])
                ev.tickets[t["seat"]] = Ticket(t["seat"], t["buyer"], t["price"])
                if progress and i % 500 == 0: progress(i / n)
            if progress: progress(1.0)
            log.info("loaded %s: %d events, %d tickets", path, len(self.events), n)
        except (json.JSONDecodeError, KeyError, TypeError, OSError) as e:
            log.error("bad file %s: %r", path, e)
            raise DataFileError(f"Файл пошкоджений або має неправильну структуру: {e!r}")

    def save(self, path):
        d = {"venues": [{"name": v.name, "seats": v.seats} for v in self.venues.values()],
             "events": [{"name": e.name, "type": e.kind, "venue": e.venue.name,
                         "start": e.start.strftime(FMT), "duration": e.duration,
                         "base_price": e.base_price} for e in self.events.values()],
             "tickets": [{"event": e.name, "seat": t.seat, "buyer": t.buyer, "price": t.price}
                         for e in self.events.values() for t in e.tickets.values()]}
        with open(path, "w", encoding="utf-8") as f: json.dump(d, f, ensure_ascii=False, indent=1)

    # ---- паралельні задачі ----
    def revenue(self, workers=4):
        with ThreadPoolExecutor(workers) as ex:
            evs = list(self.events.values())
            return list(zip(evs, ex.map(lambda e: e.revenue(), evs)))

    def overlaps(self, workers=4):
        def per_venue(evs):
            evs = sorted(evs, key=lambda e: e.start); out = []
            for i, a in enumerate(evs):
                for b in evs[i + 1:]:
                    if b.start >= a.end: break
                    out.append((a.name, b.name, a.venue.name))
            return out
        groups: dict[str, list] = {}
        for e in self.events.values(): groups.setdefault(e.venue.name, []).append(e)
        with ThreadPoolExecutor(workers) as ex:
            return [x for r in ex.map(per_venue, groups.values()) for x in r]

    def export_revenue_xml(self, path):
        root = ET.Element("revenue_report", generated=datetime.now().isoformat(timespec="seconds"))
        total = 0
        for e, r in self.revenue():
            ET.SubElement(root, "event", name=e.name, type=e.kind, tickets=str(len(e.tickets)),
                          revenue=f"{r:.2f}"); total += r
        ET.SubElement(root, "total").text = f"{total:.2f}"
        ET.indent(root); ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
