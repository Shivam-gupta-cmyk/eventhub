# EventHub API

A Django REST Framework backend API for a simplified event ticketing platform. Users can browse events, filter them by status or venue, reserve seats with availability validation, and cancel reservations.

## How to Run the Project

1. **Create and activate a virtual environment**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

3. **Apply migrations**

   ```bash
   python manage.py migrate
   ```

4. **Start the development server**

   ```bash
   python manage.py runserver
   ```

5. **Run the test suite**

   ```bash
   python manage.py test
   ```

## Endpoints

### Events

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/events/` | List all events (supports `?status=` and `?venue=` filters) |
| `POST` | `/api/events/` | Create a new event |
| `GET` | `/api/events/{id}/` | Retrieve a single event (includes `reservations_count`) |
| `PUT` | `/api/events/{id}/` | Replace an event |
| `PATCH` | `/api/events/{id}/` | Partially update an event |
| `DELETE` | `/api/events/{id}/` | Delete an event |

### Reservations

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/reservations/` | List all reservations (supports `?event_id=` filter) |
| `POST` | `/api/reservations/` | Create a reservation and deduct seats from the event |
| `GET` | `/api/reservations/{id}/` | Retrieve a single reservation |
| `PUT` | `/api/reservations/{id}/` | Replace a reservation |
| `PATCH` | `/api/reservations/{id}/` | Partially update a reservation |
| `DELETE` | `/api/reservations/{id}/` | Delete a reservation |
| `POST` | `/api/reservations/{id}/cancel/` | Cancel a reservation and restore seats to the event |

## Design Decision

**Seat deduction inside `ReservationSerializer.create()`:** Deducting `available_seats` on the related `Event` and creating the `Reservation` inside the same `create()` method keeps both writes together in one cohesive place and ensures API validation (`validate_seats_reserved` and `validate`) runs before modifying seat counts. For high-concurrency production workloads where two users could hit the endpoint at the exact same moment, the next step would be wrapping the check and update in `transaction.atomic()` with row-level locking (`select_for_update()`).
