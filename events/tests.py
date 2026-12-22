from datetime import date

from rest_framework import status
from rest_framework.test import APITestCase

from .models import Event, Reservation


class EventHubAPITests(APITestCase):
    def setUp(self):
        self.event = Event.objects.create(
            title='PyCon India 2025',
            venue='NIMHANS Convention Centre, Bangalore',
            date=date(2025, 9, 20),
            total_seats=5,
            available_seats=5,
            status='upcoming',
        )
        self.completed_event = Event.objects.create(
            title='DjangoCon Past',
            venue='Mumbai Tech Hall',
            date=date(2024, 5, 10),
            total_seats=100,
            available_seats=10,
            status='completed',
        )

    def test_create_event(self):
        payload = {
            'title': 'DRF Workshop',
            'venue': 'Indiranagar Hub, Bangalore',
            'date': '2025-10-01',
            'total_seats': 50,
            'available_seats': 50,
            'status': 'upcoming',
        }
        response = self.client.post('/api/events/', payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['title'], 'DRF Workshop')
        self.assertEqual(response.data['reservations_count'], 0)

    def test_create_event_available_exceeds_total(self):
        payload = {
            'title': 'Invalid Event',
            'venue': 'Test Venue',
            'date': '2025-10-01',
            'total_seats': 10,
            'available_seats': 15,
            'status': 'upcoming',
        }
        response = self.client.post('/api/events/', payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('available_seats cannot exceed total_seats.', str(response.data))

    def test_list_and_filter_events(self):
        list_resp = self.client.get('/api/events/')
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_resp.data), 2)

        status_resp = self.client.get('/api/events/?status=upcoming')
        self.assertEqual(status_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(status_resp.data), 1)
        self.assertEqual(status_resp.data[0]['title'], 'PyCon India 2025')

        venue_resp = self.client.get('/api/events/?venue=bangalore')
        self.assertEqual(venue_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(venue_resp.data), 1)
        self.assertEqual(venue_resp.data[0]['id'], self.event.id)

    def test_create_reservation_deducts_seats(self):
        payload = {
            'event': self.event.id,
            'attendee_name': 'Priya Sharma',
            'attendee_email': 'priya@example.com',
            'seats_reserved': 2,
        }
        response = self.client.post('/api/reservations/', payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['status'], 'confirmed')
        self.assertEqual(response.data['seats_reserved'], 2)

        self.event.refresh_from_db()
        self.assertEqual(self.event.available_seats, 3)

        event_resp = self.client.get(f'/api/events/{self.event.id}/')
        self.assertEqual(event_resp.data['reservations_count'], 1)

    def test_overbooking_returns_400(self):
        self.event.available_seats = 1
        self.event.save()

        payload = {
            'event': self.event.id,
            'attendee_name': 'Aarav Patel',
            'attendee_email': 'aarav@example.com',
            'seats_reserved': 2,
        }
        response = self.client.post('/api/reservations/', payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data,
            {'non_field_errors': ['Only 1 seat(s) available.']},
        )

        self.event.refresh_from_db()
        self.assertEqual(self.event.available_seats, 1)

    def test_zero_seats_and_non_bookable_event_return_400(self):
        zero_resp = self.client.post(
            '/api/reservations/',
            {
                'event': self.event.id,
                'attendee_name': 'Zero User',
                'attendee_email': 'zero@example.com',
                'seats_reserved': 0,
            },
            format='json',
        )
        self.assertEqual(zero_resp.status_code, status.HTTP_400_BAD_REQUEST)

        closed_resp = self.client.post(
            '/api/reservations/',
            {
                'event': self.completed_event.id,
                'attendee_name': 'Late User',
                'attendee_email': 'late@example.com',
                'seats_reserved': 1,
            },
            format='json',
        )
        self.assertEqual(closed_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Cannot reserve seats for a completed event.', str(closed_resp.data))

    def test_cancel_reservation_restores_seats(self):
        res = self.client.post(
            '/api/reservations/',
            {
                'event': self.event.id,
                'attendee_name': 'Priya Sharma',
                'attendee_email': 'priya@example.com',
                'seats_reserved': 3,
            },
            format='json',
        )
        reservation_id = res.data['id']

        cancel_resp = self.client.post(f'/api/reservations/{reservation_id}/cancel/')
        self.assertEqual(cancel_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(cancel_resp.data['status'], 'cancelled')

        self.event.refresh_from_db()
        self.assertEqual(self.event.available_seats, 5)

        event_resp = self.client.get(f'/api/events/{self.event.id}/')
        self.assertEqual(event_resp.data['reservations_count'], 0)

        double_cancel = self.client.post(f'/api/reservations/{reservation_id}/cancel/')
        self.assertEqual(double_cancel.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(double_cancel.data, {'error': 'Already cancelled.'})

    def test_filter_reservations_by_event_id(self):
        Reservation.objects.create(
            event=self.event,
            attendee_name='Priya Sharma',
            attendee_email='priya@example.com',
            seats_reserved=1,
        )
        Reservation.objects.create(
            event=self.completed_event,
            attendee_name='Other User',
            attendee_email='other@example.com',
            seats_reserved=1,
        )

        resp = self.client.get(f'/api/reservations/?event_id={self.event.id}')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data), 1)
        self.assertEqual(resp.data[0]['attendee_name'], 'Priya Sharma')

    def test_patch_event_preserves_seat_validation(self):
        resp = self.client.patch(
            f'/api/events/{self.event.id}/',
            {'status': 'ongoing'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['status'], 'ongoing')

        bad_patch = self.client.patch(
            f'/api/events/{self.event.id}/',
            {'available_seats': 999},
            format='json',
        )
        self.assertEqual(bad_patch.status_code, status.HTTP_400_BAD_REQUEST)

    def test_middleware_logs_requests(self):
        with self.assertLogs('events.middleware', level='INFO') as cm:
            response = self.client.get('/api/events/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(any('GET /api/events/ - 200 -' in msg for msg in cm.output))
