"""python generate_data.py [кількість_квитків]  ->  events.json"""
import json, random, sys
from datetime import datetime, timedelta
from models import FMT

n_tickets = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
venues = [{"name": f"Зал {i}", "seats": s} for i, s in enumerate([300, 500, 1000, 2000, 5000], 1)]
types = ["Concert", "TheaterShow", "SportMatch"]
base = datetime.now() + timedelta(days=1)
events = [{"name": f"Подія {i}", "type": types[i % 3], "venue": venues[i % 5]["name"],
           "start": (base + timedelta(hours=i * 5)).strftime(FMT),
           "duration": random.choice([90, 120, 180]), "base_price": random.choice([200, 350, 500, 800])}
          for i in range(60)]
seats = {v["name"]: v["seats"] for v in venues}
pool = [(e, s) for e in events for s in range(1, seats[e["venue"]] + 1)]
random.shuffle(pool)
tickets = [{"event": e["name"], "seat": s, "buyer": f"Покупець {random.randint(1, 9999)}",
            "price": e["base_price"]} for e, s in pool[:n_tickets]]
json.dump({"venues": venues, "events": events, "tickets": tickets},
          open("events.json", "w", encoding="utf-8"), ensure_ascii=False)
print(len(events), "подій,", len(tickets), "квитків")
