import json
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta
from io import StringIO
import importlib.util
from pathlib import Path
import tempfile

import pytz
from dateutil.tz import tzical
from dateutil.rrule import rrulestr
from icalendar import Calendar, Event

MODULE_PATH = Path(__file__).resolve().parents[1] / 'scripts' / 'combine-calendars.py'
SPEC = importlib.util.spec_from_file_location('combine_calendars', MODULE_PATH)
COMBINE_CALENDARS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(COMBINE_CALENDARS)
combine_calendars = COMBINE_CALENDARS.combine_calendars
build_kitchen_feed = COMBINE_CALENDARS.build_kitchen_feed
load_cached_source_calendar = COMBINE_CALENDARS.load_cached_source_calendar
load_local_calendar = COMBINE_CALENDARS.load_local_calendar
EMAIL_EVENTS_PATH = Path(__file__).resolve().parents[1] / 'family' / 'family-email-events.ics'


def make_calendar(uid, summary='Practice'):
    calendar = Calendar()
    event = Event()
    central = pytz.timezone('America/Chicago')
    event.add('uid', uid)
    event.add('summary', summary)
    event.add('dtstart', central.localize(datetime(2026, 8, 18, 18, 0)))
    event.add('dtend', central.localize(datetime(2026, 8, 18, 19, 0)))
    calendar.add_component(event)
    return calendar


class CombineCalendarsTest(unittest.TestCase):
    def test_source_health_marks_cached_and_unavailable_without_secrets(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'feed.json'
            for health, complete in [
                ([{'name': 'Family', 'status': 'live'}], True),
                ([{'name': 'Family', 'status': 'cached'}], False),
                ([{'name': 'School', 'status': 'unavailable'}], False),
            ]:
                COMBINE_CALENDARS.write_kitchen_feed(Calendar(), output, health)
                feed = json.loads(output.read_text())
                self.assertEqual(feed['complete'], complete)
                self.assertEqual(feed['source_health'], health)

    def test_main_tracks_shared_and_kitchen_source_failures(self):
        shared = [{'name': 'Live', 'url': 'https://example.invalid'},
                  {'name': 'Cached', 'url': 'https://example.invalid'},
                  {'name': 'Missing', 'url': 'https://example.invalid'}]
        kitchen = [{'name': 'School', 'url': 'https://example.invalid'}]
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(COMBINE_CALENDARS, 'CALENDARS', shared), \
                patch.object(COMBINE_CALENDARS, 'KITCHEN_ONLY_CALENDARS', kitchen), \
                patch.object(COMBINE_CALENDARS, 'TEST_MODE', False), \
                patch.object(COMBINE_CALENDARS, 'OUTPUT_FILE', Path(folder) / 'combined.ics'), \
                patch.object(COMBINE_CALENDARS, 'fetch_calendar', side_effect=[Calendar(), None, None, None]), \
                patch.object(COMBINE_CALENDARS, 'load_cached_source_calendar', side_effect=[Calendar(), None]), \
                patch.object(COMBINE_CALENDARS, 'write_kitchen_feed') as writer:
            self.assertEqual(COMBINE_CALENDARS.main(), 0)
            health = writer.call_args.kwargs['source_health']
            self.assertEqual([s['status'] for s in health], ['live', 'cached', 'unavailable', 'unavailable'])
            self.assertEqual([s['name'] for s in health], ['Live', 'Cached', 'Missing', 'School'])

    def test_school_closures_merge_only_identical_date_ranges(self):
        calendar = Calendar()
        for uid, title, source, end_day in [
            ('school', 'NO SCHOOL Professional Learning', 'Overland Trail Elementary', 10),
            ('family', 'No School - Madison, Will, Max', 'Family Email Events', 10),
            ('different', 'NO SCHOOL Extended Closure', 'Overland Trail Elementary', 11),
        ]:
            event = Event()
            event.add('uid', uid)
            event.add('summary', title)
            event.add('dtstart', datetime(2026, 11, 9).date())
            event.add('dtend', datetime(2026, 11, end_day).date())
            event.add('x-source-calendar', source)
            calendar.add_component(event)
        rows = build_kitchen_feed(calendar, now=pytz.UTC.localize(datetime(2026, 11, 8)))['events']
        self.assertEqual(2, len(rows))
        self.assertEqual(1, sum(e['source'] == 'Family Email Events' for e in rows))
        self.assertEqual({'2026-11-10', '2026-11-11'}, {e['end'] for e in rows})

    def test_private_basketball_env_sources_and_missing_secret(self):
        sources = [{'name': 'Will Basketball', 'url_env': 'TEST_BASKETBALL_URL'}]
        with patch.dict(COMBINE_CALENDARS.os.environ, {'TEST_BASKETBALL_URL': 'https://example.invalid/private'}, clear=True):
            self.assertEqual(COMBINE_CALENDARS.expand_calendar_sources(sources)[0]['url'], 'https://example.invalid/private')
        with patch.dict(COMBINE_CALENDARS.os.environ, {}, clear=True):
            expanded = COMBINE_CALENDARS.expand_calendar_sources(sources)
            self.assertEqual(expanded[0]['base_name'], 'Will Basketball')
            self.assertIsNone(expanded[0]['url'])
            self.assertIsNone(COMBINE_CALENDARS.fetch_calendar(None, 'Will Basketball'))

    def test_max_basketball_source_is_registered(self):
        self.assertEqual(
            COMBINE_CALENDARS.PRIVATE_BASKETBALL_SOURCES['Max Basketball'],
            'MAX_BASKETBALL_ICS_URL',
        )
        self.assertEqual(
            COMBINE_CALENDARS.CALENDAR_LABEL_MAP['Max Basketball'],
            ('Max', 'Basketball'),
        )
        source = make_calendar('max-basketball-practice', 'Lil Cougars Practice')
        combined = combine_calendars([source], ['Max Basketball'])
        event = combined.walk('VEVENT')[0]
        self.assertEqual(str(event['SUMMARY']), 'Max Basketball: Lil Cougars Practice')
        feed = build_kitchen_feed(combined, now=pytz.UTC.localize(datetime(2026, 8, 18)))
        self.assertEqual(['Max'], feed['events'][0]['children'])
        self.assertEqual('Max Basketball', feed['events'][0]['source'])

    def test_basketball_schedule_only_labels_dedup_and_cached_recovery(self):
        source = make_calendar('basketball-game', 'Game vs Visitors')
        event = source.walk('VEVENT')[0]
        for field in ['description', 'url', 'organizer', 'attendee', 'x-private']:
            event.add(field, 'private-value')
        event.add('rrule', {'freq': 'weekly', 'count': 2})
        combined = combine_calendars([source, Calendar.from_ical(source.to_ical())],
                                     ['Will Basketball', 'Will Basketball'])
        self.assertEqual(1, len(combined.walk('VEVENT')))
        event = combined.walk('VEVENT')[0]
        self.assertEqual(str(event['SUMMARY']), 'Will Basketball: Game vs Visitors')
        self.assertIn('RRULE', event)
        self.assertNotIn(b'private-value', combined.to_ical())
        feed = build_kitchen_feed(combined, now=pytz.UTC.localize(datetime(2026, 8, 18)))
        self.assertEqual(['Will'], feed['events'][0]['children'])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'cached.ics'
            path.write_bytes(combined.to_ical())
            recovered = load_cached_source_calendar('Will Basketball', output_file=path)
            self.assertEqual(1, len(recovered.walk('VEVENT')))

    def test_http_error_status_preserved_and_404_not_retried(self):
        response = COMBINE_CALENDARS.requests.Response()
        response.status_code = 404
        response.reason = 'Not Found'
        secret_url = 'https://example.invalid/feed?token=do-not-log'
        response.url = secret_url
        error = COMBINE_CALENDARS.requests.exceptions.HTTPError(secret_url, response=response)
        with patch.object(COMBINE_CALENDARS.requests, 'get', side_effect=error) as get, patch.object(COMBINE_CALENDARS.time, 'sleep') as sleep, self.assertLogs(COMBINE_CALENDARS.logger, level='WARNING') as logs:
            self.assertIsNone(COMBINE_CALENDARS.fetch_calendar(secret_url, 'Synthetic soccer'))
        get.assert_called_once()
        sleep.assert_not_called()
        output = '\n'.join(logs.output)
        self.assertIn('404 Not Found', output)
        self.assertNotIn('No response object', output)
        self.assertNotIn(secret_url, output)

    def test_fetch_logs_never_expose_private_url_on_error(self):
        secret_url = 'https://example.invalid/feed?token=do-not-log'
        with patch.object(COMBINE_CALENDARS.requests, 'get', side_effect=COMBINE_CALENDARS.requests.exceptions.ConnectionError(secret_url)), patch.object(COMBINE_CALENDARS.time, 'sleep'), self.assertLogs(COMBINE_CALENDARS.logger, level='INFO') as logs:
            self.assertIsNone(COMBINE_CALENDARS.fetch_calendar(secret_url, 'Will Basketball'))
        self.assertNotIn(secret_url, '\n'.join(logs.output))
        self.assertNotIn('do-not-log', '\n'.join(logs.output))

    def test_embedded_chicago_zone_keeps_weekly_class_at_local_time_across_dst(self):
        source = make_calendar('weekly-class', 'Religious Education')
        event = source.walk('VEVENT')[0]
        event.add('rrule', {'freq': 'weekly', 'byday': ['TU']})
        original = event.to_ical()

        combined = combine_calendars([source])
        serialized = combined.to_ical().decode()
        zones = combined.walk('VTIMEZONE')
        self.assertEqual(['America/Chicago'], [str(z['TZID']) for z in zones])
        for observance in zones[0].subcomponents:
            dates = observance.get('RDATE', [])
            for property_value in dates if isinstance(dates, list) else [dates]:
                self.assertEqual(1, len(property_value.dts))
        self.assertEqual(original, combined.walk('VEVENT')[0].to_ical())
        self.assertLess(serialized.index('BEGIN:VTIMEZONE'), serialized.index('BEGIN:VEVENT'))
        # Parse only the embedded definition with an independent parser; do not
        # let the host's IANA database hide an incomplete VTIMEZONE.
        zone = tzical(StringIO(serialized)).get('America/Chicago')
        recurrence = rrulestr('FREQ=WEEKLY;BYDAY=TU',
                             dtstart=datetime(2026, 9, 15, 16, 30, tzinfo=zone))
        for year, month, day, offset in [(2026, 9, 22, -5), (2026, 11, 3, -6),
                                        (2027, 3, 16, -5)]:
            occurrence = recurrence.after(datetime(year, month, day, tzinfo=zone))
            self.assertEqual((year, month, day, 16, 30),
                             (occurrence.year, occurrence.month, occurrence.day,
                              occurrence.hour, occurrence.minute))
            self.assertEqual(timedelta(hours=offset), occurrence.utcoffset())

    def test_preserves_custom_source_timezone_once(self):
        source = Calendar.from_ical('''BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VTIMEZONE
TZID:Provider/Custom
BEGIN:STANDARD
DTSTART:19700101T000000
TZOFFSETFROM:-0600
TZOFFSETTO:-0600
END:STANDARD
END:VTIMEZONE
BEGIN:VEVENT
UID:custom-event
SUMMARY:Practice
DTSTART;TZID=Provider/Custom:20260922T163000
DTEND;TZID=Provider/Custom:20260922T174500
END:VEVENT
END:VCALENDAR
''')
        combined = combine_calendars([source, source])
        self.assertEqual(1, len(combined.walk('VTIMEZONE')))
        self.assertEqual(source.walk('VTIMEZONE')[0].to_ical(),
                         combined.walk('VTIMEZONE')[0].to_ical())
        combined.walk('VEVENT')[0]['X-SOURCE-CALENDAR'] = 'Custom provider'
        with tempfile.TemporaryDirectory() as directory:
            cached_path = Path(directory) / 'combined.ics'
            cached_path.write_bytes(combined.to_ical())
            cached = load_cached_source_calendar('Custom provider', cached_path)
        restored = combine_calendars([cached])
        self.assertEqual(source.walk('VTIMEZONE')[0].to_ical(),
                         restored.walk('VTIMEZONE')[0].to_ical())

    def test_timezone_references_in_recurrence_dates_are_included(self):
        source = Calendar.from_ical('''BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:exception-dates
SUMMARY:Practice
DTSTART:20260922T213000Z
RDATE;TZID=America/Chicago:20260929T163000,20261006T163000
EXDATE;TZID=America/New_York:20261006T173000
END:VEVENT
END:VCALENDAR
''')
        combined = combine_calendars([source])
        self.assertEqual({'America/Chicago', 'America/New_York'},
                         {str(z['TZID']) for z in combined.walk('VTIMEZONE')})

    def test_unknown_timezone_does_not_publish_ambiguous_feed(self):
        source = make_calendar('unknown-zone')
        source.walk('VEVENT')[0]['DTSTART'].params['TZID'] = 'Unknown/Zone'
        with self.assertRaisesRegex(ValueError, 'No time-zone definition'):
            combine_calendars([source])

    def test_utc_and_all_day_events_need_no_timezone_definition(self):
        source = Calendar.from_ical('''BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:utc-event
SUMMARY:Practice
DTSTART:20260922T213000Z
END:VEVENT
BEGIN:VEVENT
UID:all-day-event
SUMMARY:School
DTSTART;VALUE=DATE:20260922
END:VEVENT
END:VCALENDAR
''')
        combined = combine_calendars([source])
        self.assertEqual([], combined.walk('VTIMEZONE'))
        self.assertEqual([e.to_ical() for e in source.walk('VEVENT')],
                         [e.to_ical() for e in combined.walk('VEVENT')])

    def test_ote_is_a_kitchen_only_source(self):
        self.assertNotIn(
            'Overland Trail Elementary',
            [calendar['name'] for calendar in COMBINE_CALENDARS.PRODUCTION_CALENDARS],
        )
        source = next(
            calendar
            for calendar in COMBINE_CALENDARS.KITCHEN_ONLY_PRODUCTION_CALENDARS
            if calendar['name'] == 'Overland Trail Elementary'
        )

        self.assertIn('ote.bluevalleyk12.org', source['url'])

    def test_kitchen_feed_can_include_ote_without_changing_family_calendar(self):
        family_calendar = make_calendar('family-event', 'Family Practice')
        school_calendar = make_calendar('ote-event', 'OTE Assembly')

        family_combined = combine_calendars(
            [family_calendar],
            ['Family Email Events'],
        )
        kitchen_combined = combine_calendars(
            [family_calendar, school_calendar],
            ['Family Email Events', 'Overland Trail Elementary'],
        )

        self.assertEqual(
            ['Family Email Events'],
            [
                str(event.get('X-SOURCE-CALENDAR', '') or '')
                for event in family_combined.walk('VEVENT')
            ],
        )
        self.assertEqual(
            ['Family Email Events', 'Overland Trail Elementary'],
            [
                str(event.get('X-SOURCE-CALENDAR', '') or '')
                for event in kitchen_combined.walk('VEVENT')
            ],
        )

    def test_kitchen_feed_expands_recurring_events_and_hides_descriptions(self):
        calendar = Calendar()
        event = Event()
        central = pytz.timezone('America/Chicago')
        event.add('uid', 'kitchen-weekly')
        event.add('summary', 'Will Soccer: Practice')
        event.add('dtstart', central.localize(datetime(2026, 9, 7, 17, 30)))
        event.add('dtend', central.localize(datetime(2026, 9, 7, 18, 30)))
        event.add('rrule', {'freq': 'weekly', 'count': 3, 'byday': ['MO']})
        event.add('location', 'Scheels Field 9N')
        event.add('description', 'Private preparation details')
        event.add('x-source-calendar', 'Will Soccer')
        calendar.add_component(event)

        feed = build_kitchen_feed(
            calendar,
            now=central.localize(datetime(2026, 9, 7, 8, 0)),
            days=21,
        )

        self.assertEqual(3, len(feed['events']))
        self.assertEqual(
            [
                '2026-09-07T17:30:00-05:00',
                '2026-09-14T17:30:00-05:00',
                '2026-09-21T17:30:00-05:00',
            ],
            [event['start'] for event in feed['events']],
        )
        self.assertEqual('Scheels Field 9N', feed['events'][0]['location'])
        self.assertNotIn('description', feed['events'][0])

    def test_kitchen_includes_actual_school_rotation_after_initial_dates(self):
        calendar = Calendar.from_ical(EMAIL_EVENTS_PATH.read_bytes())
        original = calendar.to_ical()
        feed = build_kitchen_feed(calendar, now=datetime(2026, 9, 30, 8), days=8)
        specials = [(e['start'], e['summary']) for e in feed['events']
                    if e['summary'] in {f'{kid}: {activity}'
                       for kid in ('Madison', 'Will', 'Max')
                       for activity in ('PE', 'Library')}]
        self.assertEqual([
            ('2026-09-30', 'Madison: Library'),
            ('2026-09-30', 'Max: PE'),
            ('2026-09-30', 'Will: PE'),
            ('2026-10-01', 'Max: Library'),
            ('2026-10-02', 'Will: Library'),
            ('2026-10-05', 'Max: PE'),
            ('2026-10-06', 'Madison: PE'),
            ('2026-10-06', 'Will: PE'),
            ('2026-10-07', 'Madison: Library'),
            ('2026-10-07', 'Max: PE'),
            ('2026-10-07', 'Will: PE'),
        ], specials)
        self.assertEqual(original, calendar.to_ical())
        for event in feed['events']:
            if (event['start'], event['summary']) in specials:
                self.assertTrue(event['all_day'])
                self.assertEqual(timedelta(days=1),
                                 datetime.fromisoformat(event['end']) -
                                 datetime.fromisoformat(event['start']))
                self.assertNotIn('description', event)

    def test_kitchen_combines_rules_dates_exclusions_and_exceptions(self):
        calendar = Calendar.from_ical('''BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:rotation
SUMMARY:Library
DTSTART;VALUE=DATE:20260928
DTEND;VALUE=DATE:20260929
RRULE:FREQ=DAILY;COUNT=3
RDATE;VALUE=DATE:20260930,20261001,20261002
RDATE;VALUE=DATE:20261003,20261004
EXDATE;VALUE=DATE:20260928,20260929
EXDATE;VALUE=DATE:20261004
END:VEVENT
BEGIN:VEVENT
UID:rotation
RECURRENCE-ID;VALUE=DATE:20261001
DTSTART;VALUE=DATE:20261001
STATUS:CANCELLED
END:VEVENT
BEGIN:VEVENT
UID:rotation
RECURRENCE-ID;VALUE=DATE:20261002
DTSTART;VALUE=DATE:20261005
DTEND;VALUE=DATE:20261006
SUMMARY:Library moved
END:VEVENT
END:VCALENDAR
''')
        feed = build_kitchen_feed(calendar, now=datetime(2026, 9, 28), days=8)
        self.assertEqual([
            ('2026-09-30', 'Library'),
            ('2026-10-03', 'Library'),
            ('2026-10-05', 'Library moved'),
        ], [(e['start'], e['summary']) for e in feed['events']])

    def test_kitchen_explicit_dates_preserve_timezone_and_exclusions(self):
        calendar = Calendar.from_ical('''BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:explicit-times
SUMMARY:Practice
DTSTART:20260701T213000Z
DTEND:20260701T223000Z
RDATE;TZID=America/Chicago:20261030T163000,20261102T163000
RDATE;TZID=America/Chicago:20270104T163000,20270315T163000
EXDATE:20261102T223000Z
END:VEVENT
END:VCALENDAR
''')
        feed = build_kitchen_feed(calendar, now=datetime(2026, 7, 1), days=300)
        self.assertEqual([
            '2026-07-01T16:30:00-05:00',
            '2026-10-30T16:30:00-05:00',
            '2027-01-04T16:30:00-06:00',
            '2027-03-15T16:30:00-05:00',
        ], [e['start'] for e in feed['events']])
        for event in feed['events']:
            self.assertFalse(event['all_day'])
            self.assertEqual(timedelta(hours=1),
                             datetime.fromisoformat(event['end']) -
                             datetime.fromisoformat(event['start']))

    def test_kitchen_weekly_rule_keeps_wall_time_across_both_dst_changes(self):
        calendar = Calendar.from_ical('''BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:weekly-dst
SUMMARY:Practice
DTSTART;TZID=America/Chicago:20261026T163000
DTEND;TZID=America/Chicago:20261026T173000
RRULE:FREQ=WEEKLY;COUNT=21
END:VEVENT
END:VCALENDAR
''')
        feed = build_kitchen_feed(calendar, now=datetime(2026, 10, 26), days=150)
        starts = [e['start'] for e in feed['events']]
        self.assertEqual(21, len(starts))
        self.assertIn('2026-11-02T16:30:00-06:00', starts)
        self.assertIn('2027-03-15T16:30:00-05:00', starts)
        self.assertTrue(all('T16:30:00' in value for value in starts))

    def test_kitchen_utc_rule_keeps_utc_time_across_dst(self):
        calendar = Calendar.from_ical('''BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:utc-rule
SUMMARY:Practice
DTSTART:20261026T213000Z
DTEND:20261026T223000Z
RRULE:FREQ=WEEKLY;COUNT=2
END:VEVENT
END:VCALENDAR
''')
        feed = build_kitchen_feed(calendar, now=datetime(2026, 10, 26), days=14)
        self.assertEqual(['2026-10-26T16:30:00-05:00', '2026-11-02T15:30:00-06:00'],
                         [e['start'] for e in feed['events']])

    def test_loads_sanitized_email_events(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        events = list(calendar.walk('VEVENT'))

        hockey_events = [
            event
            for event in events
            if str(event['SUMMARY']).endswith('Learn to Play Hockey')
        ]
        self.assertEqual(4, len(hockey_events))

        early_events = [
            event
            for event in hockey_events
            if str(event['UID']).endswith('20260801@paulsnider.net')
        ]
        self.assertEqual(2, len(early_events))
        for event in early_events:
            self.assertEqual('2026-08-01T08:00:00-05:00', event['DTSTART'].dt.isoformat())
            self.assertEqual('2026-08-01T08:40:00-05:00', event['DTEND'].dt.isoformat())
            self.assertEqual([8], event['RRULE']['COUNT'])
            self.assertEqual(['SA'], [str(day) for day in event['RRULE']['BYDAY']])
            self.assertEqual(
                ['2026-09-26T08:00:00-05:00'],
                [value.dt.isoformat() for value in event['RDATE'].dts],
            )
            self.assertEqual(
                ['2026-09-05T08:00:00-05:00'],
                [value.dt.isoformat() for value in event['EXDATE'].dts],
            )
            self.assertEqual(
                '19900 Johnson Dr., Shawnee, KS 66218',
                str(event['LOCATION']),
            )

        late_events = [
            event
            for event in hockey_events
            if str(event['UID']).endswith('20261010@paulsnider.net')
        ]
        self.assertEqual(2, len(late_events))
        for event in late_events:
            self.assertEqual('2026-10-10T08:00:00-05:00', event['DTSTART'].dt.isoformat())
            self.assertEqual('2026-10-10T08:40:00-05:00', event['DTEND'].dt.isoformat())
            self.assertEqual([9], event['RRULE']['COUNT'])
            self.assertEqual(['SA'], [str(day) for day in event['RRULE']['BYDAY']])
            self.assertEqual(
                ['2026-11-28T08:00:00-06:00'],
                [value.dt.isoformat() for value in event['EXDATE'].dts],
            )
            self.assertEqual(
                '19900 Johnson Dr., Shawnee, KS 66218',
                str(event['LOCATION']),
            )

        source = EMAIL_EVENTS_PATH.read_text()
        # The two musical events cite the school's public performing-arts page.
        source = source.replace(
            'DESCRIPTION:Blue Valley High drama musical. Source: '
            'https://www.bluevalleyk12.org/programs/performingarts\n', ''
        )
        for private_field in ('ATTENDEE', 'ORGANIZER', 'Passcode:', 'https://'):
            self.assertFalse(private_field in source,
                             'Disallowed contact or link field in public email calendar')
        combined = Calendar.from_ical(EMAIL_EVENTS_PATH.with_name(
            'family-calendar-combined.ics').read_bytes())
        for event in combined.walk('VEVENT'):
            for field in ('DESCRIPTION', 'LOCATION', 'URL'):
                self.assertFalse(bool(COMBINE_CALENDARS.MEETING_ACCESS.search(
                    str(event.get(field, '')))), 'Meeting access found in public combined calendar')

    def test_combiner_strips_meeting_access_and_preserves_schedule(self):
        calendar = make_calendar('private-meeting', 'Family meeting')
        event = calendar.walk('VEVENT')[0]
        event.add('description', 'Discussion notes\nhttps://teams.microsoft.com/l/meetup-join/example')
        event.add('url', 'https://meet.google.com/abc-defg-hij')
        event.add('location', 'Town Hall')
        event.add('attendee', 'mailto:someone@example.test')
        event.add('conference', 'https://example.test/private-conference')
        expected = {key: event[key].to_ical() for key in
                    ('UID', 'SUMMARY', 'DTSTART', 'DTEND', 'LOCATION')}
        result = combine_calendars([calendar]).walk('VEVENT')[0]
        self.assertEqual(expected, {key: result[key].to_ical() for key in expected})
        for field in ('DESCRIPTION', 'URL', 'ATTENDEE', 'CONFERENCE'):
            self.assertNotIn(field, result)

    def test_footloose_checkin_and_arrival_preserve_activity_details(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        events = {str(e['UID']): e for e in calendar.walk('VEVENT')}
        clinic = events['madison-footloose-clinic-20261114@paulsnider.net']
        matinee = events['madison-footloose-matinee-20261121@paulsnider.net']
        self.assertEqual('2026-11-14T09:15:00-06:00', clinic['DTSTART'].dt.isoformat())
        self.assertEqual('2026-11-14T11:30:00-06:00', clinic['DTEND'].dt.isoformat())
        self.assertEqual('2026-11-21T13:15:00-06:00', matinee['DTSTART'].dt.isoformat())
        self.assertEqual('2026-11-21T16:30:00-06:00', matinee['DTEND'].dt.isoformat())
        self.assertIn('Clinic runs 9:30-11:30am', str(clinic['DESCRIPTION']))
        self.assertIn('Matinee starts 2:00pm', str(matinee['DESCRIPTION']))
        self.assertIn('End time approximate', str(matinee['DESCRIPTION']))
        for event in (clinic, matinee):
            self.assertNotIn('https://', str(event.get('DESCRIPTION', '')))

    def test_madison_gymnastics_recurs_tuesday_and_thursday_from_november(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        gymnastics_events = [
            event
            for event in calendar.walk('VEVENT')
            if str(event['SUMMARY']) == 'Madison: Gymnastics'
        ]

        self.assertEqual(1, len(gymnastics_events))
        self.assertEqual(
            {'TU', 'TH'},
            {
                str(day)
                for event in gymnastics_events
                for day in event['RRULE']['BYDAY']
            },
        )
        self.assertNotIn(
            'family-email-1727ab39e92ea72f49d6d052@paulsnider.net',
            {str(event['UID']) for event in gymnastics_events},
        )

    def test_back_to_school_night_combines_all_three_kids(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        matching_events = [
            event
            for event in calendar.walk('VEVENT')
            if str(event['UID']) == 'back-to-school-night-20260820@paulsnider.net'
        ]

        self.assertEqual(1, len(matching_events))
        event = matching_events[0]
        self.assertEqual(
            'Back-to-School Night - Madison, Will, Max',
            str(event['SUMMARY']),
        )
        self.assertEqual(
            '2026-08-20T17:00:00-05:00',
            event['DTSTART'].dt.isoformat(),
        )
        self.assertEqual(
            '2026-08-20T18:30:00-05:00',
            event['DTEND'].dt.isoformat(),
        )
        description = str(event['DESCRIPTION'])
        for detail in (
            'Madison (5th grade)',
            'Pod C (Room C10)',
            '5:00-5:40 PM or 5:50-6:30 PM',
            'Will (2nd grade) - 5:00-6:30 PM',
            'Max (kindergarten) - 5:00-6:30 PM',
            'PTO table in the library',
            "valid driver's license or passport",
        ):
            self.assertIn(detail, description)

    def test_grandparents_pickup_recurs_monday_and_thursday_for_all_kids(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        pickup_events = [
            event
            for event in calendar.walk('VEVENT')
            if str(event['SUMMARY'])
            == 'Grandma + Grandpa Pickup - Madison, Will, Max'
        ]

        self.assertEqual(2, len(pickup_events))
        events_by_day = {
            str(event['RRULE']['BYDAY'][0]): event
            for event in pickup_events
        }
        self.assertEqual({'MO', 'TH'}, set(events_by_day))

        monday = events_by_day['MO']
        self.assertEqual(
            '2026-08-31T17:00:00-05:00',
            monday['DTSTART'].dt.isoformat(),
        )
        self.assertEqual(
            '2026-08-31T18:00:00-05:00',
            monday['DTEND'].dt.isoformat(),
        )
        self.assertEqual(
            'Bring the kids home around 5 PM.',
            str(monday['DESCRIPTION']),
        )

        thursday = events_by_day['TH']
        self.assertEqual(
            '2026-09-03T17:00:00-05:00',
            thursday['DTSTART'].dt.isoformat(),
        )
        self.assertEqual(
            '2026-09-03T18:00:00-05:00',
            thursday['DTEND'].dt.isoformat(),
        )
        self.assertEqual('Feed the kids dinner.', str(thursday['DESCRIPTION']))

    def test_max_junior_basketball_runs_five_saturdays(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        matching_events = [
            event
            for event in calendar.walk('VEVENT')
            if str(event['UID'])
            == 'max-junior-basketball-fall-2026@paulsnider.net'
        ]

        self.assertEqual(1, len(matching_events))
        event = matching_events[0]
        self.assertEqual(
            'Max: Junior Basketball (Ages 4-5)',
            str(event['SUMMARY']),
        )
        self.assertEqual(
            '2026-11-07T09:30:00-06:00',
            event['DTSTART'].dt.isoformat(),
        )
        self.assertEqual(
            '2026-11-07T10:25:00-06:00',
            event['DTEND'].dt.isoformat(),
        )
        self.assertEqual([5], event['RRULE']['COUNT'])
        self.assertEqual(['SA'], [str(day) for day in event['RRULE']['BYDAY']])
        self.assertEqual('Morse Elementary School', str(event['LOCATION']))
        self.assertEqual(
            'Ages 4-5. Registration cost: $69.33.',
            str(event['DESCRIPTION']),
        )

    def test_try_hockey_for_free_is_shared_by_will_and_max(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        matching_events = [
            event
            for event in calendar.walk('VEVENT')
            if str(event['UID'])
            == 'try-hockey-free-20261003@paulsnider.net'
        ]

        self.assertEqual(1, len(matching_events))
        event = matching_events[0]
        self.assertEqual(
            'Try Hockey for Free - Will, Max',
            str(event['SUMMARY']),
        )
        self.assertEqual(
            '2026-10-03T15:00:00-05:00',
            event['DTSTART'].dt.isoformat(),
        )
        self.assertEqual(
            '2026-10-03T16:00:00-05:00',
            event['DTEND'].dt.isoformat(),
        )
        self.assertNotIn('RRULE', event)
        description = str(event['DESCRIPTION'])
        for detail in (
            'Ages 4+',
            'Cost: FREE',
            'registration required',
            'bike helmet works fine',
            'warm winter pants and jacket',
            'winter gloves',
            'Skates and hockey sticks are provided',
            'free arcade card',
            'one hour of non-redemption games',
            'pick it up at check-in',
            '60-minute timer starts when first swiped',
        ):
            self.assertIn(detail, description)

    def test_ote_fall_events_have_expected_times_and_shared_by_all_kids(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        events_by_uid = {
            str(event['UID']): event
            for event in calendar.walk('VEVENT')
        }

        picture_day = events_by_uid['ote-picture-day-20260918@paulsnider.net']
        self.assertEqual(
            'Picture Day - Madison, Will, Max',
            str(picture_day['SUMMARY']),
        )
        self.assertEqual('2026-09-18', picture_day['DTSTART'].dt.isoformat())
        self.assertEqual('2026-09-19', picture_day['DTEND'].dt.isoformat())
        self.assertEqual('DATE', picture_day['DTSTART'].params['VALUE'])
        self.assertEqual('DATE', picture_day['DTEND'].params['VALUE'])

        carnival = events_by_uid[
            'ote-cougars-in-the-cosmos-carnival-20261002@paulsnider.net'
        ]
        self.assertEqual(
            'Cougars in the Cosmos: Overland Trail Elementary Carnival - '
            'Madison, Will, Max',
            str(carnival['SUMMARY']),
        )
        self.assertEqual(
            '2026-10-02T17:00:00-05:00',
            carnival['DTSTART'].dt.isoformat(),
        )
        self.assertEqual(
            '2026-10-02T20:00:00-05:00',
            carnival['DTEND'].dt.isoformat(),
        )
        self.assertEqual('America/Chicago', carnival['DTSTART'].params['TZID'])
        self.assertEqual('America/Chicago', carnival['DTEND'].params['TZID'])
        self.assertEqual(
            'Overland Trail Elementary School (6225 W 133rd St, '
            'Overland Park, KS)',
            str(carnival['LOCATION']),
        )
        self.assertEqual('CONFIRMED', str(carnival['STATUS']))
        description = str(carnival['DESCRIPTION'])
        self.assertIn(
            'Official OTE PTO carnival hours: 5:00 PM - 8:00 PM',
            description,
        )

    def test_five_approved_school_events_dates_and_unknown_ends(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        expected = {
            'ote-kindergarten-pajama-day-20261021@paulsnider.net': ('Kindergarten Pajama Day', '2026-10-21', '2026-10-22'),
            'ote-fall-parade-20261030@paulsnider.net': ('OTE Fall Parade', '2026-10-30T14:15:00-05:00', None),
            'ote-veterans-day-assembly-20261113@paulsnider.net': ('OTE Veterans Day Assembly', '2026-11-13T09:15:00-06:00', None),
            'fifth-grade-elective-showcase-20261217@paulsnider.net': ('Fifth Grade Elective Showcase', '2026-12-17T09:20:00-06:00', '2026-12-17T11:25:00-06:00'),
            'ote-winter-celebration-20261218@paulsnider.net': ('Winter Celebration', '2026-12-18T11:00:00-06:00', '2026-12-18T11:45:00-06:00'),
        }
        selected = Calendar()
        for uid, (title, start, end) in expected.items():
            matches = [e for e in calendar.walk('VEVENT') if str(e['UID']) == uid]
            self.assertEqual(1, len(matches))
            e = matches[0]
            self.assertEqual(title, str(e['SUMMARY']))
            self.assertEqual(start, e['DTSTART'].dt.isoformat())
            if end is None:
                self.assertNotIn('DTEND', e)
                self.assertNotIn('DURATION', e)
                self.assertIn('End time not published', str(e['DESCRIPTION']))
            else:
                self.assertEqual(end, e['DTEND'].dt.isoformat())
            self.assertEqual('TRANSPARENT', str(e['TRANSP']))
            for field in ['URL', 'ATTENDEE', 'ORGANIZER', 'X-FAMILY-CHILDREN']:
                self.assertNotIn(field, e)
            selected.add_component(e)
        combined = combine_calendars([selected], ['Family Email Events'])
        feed = build_kitchen_feed(combined, now=pytz.UTC.localize(datetime(2026, 10, 19)), days=75)
        self.assertEqual(5, len(feed['events']))
        rows = {e['summary']: e for e in feed['events']}
        self.assertTrue(rows['Kindergarten Pajama Day']['all_day'])
        self.assertEqual('2026-10-22', rows['Kindergarten Pajama Day']['end'])
        self.assertEqual('2026-10-30T15:15:00-05:00', rows['OTE Fall Parade']['end'])
        self.assertEqual('2026-11-13T10:15:00-06:00', rows['OTE Veterans Day Assembly']['end'])
        self.assertEqual('Overland Trail Middle School', rows['Fifth Grade Elective Showcase']['location'])
        self.assertEqual('2026-12-17T11:25:00-06:00', rows['Fifth Grade Elective Showcase']['end'])
        self.assertEqual('2026-12-18T11:45:00-06:00', rows['Winter Celebration']['end'])
        self.assertTrue(all(e['children'] == [] for e in feed['events']))

    def test_religious_education_holiday_exclusions_are_generic_and_local(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        matches = [e for e in calendar.walk('VEVENT')
                   if str(e['UID']) == 'family-religious-education-20260915@paulsnider.net']
        self.assertEqual(1, len(matches))
        event = matches[0]
        self.assertEqual('Religious Education', str(event['SUMMARY']))
        self.assertEqual('2026-09-15T16:30:00-05:00', event['DTSTART'].dt.isoformat())
        self.assertEqual('2026-09-15T17:45:00-05:00', event['DTEND'].dt.isoformat())
        excluded = ['2026-11-24', '2026-12-08', '2026-12-15', '2026-12-22',
                    '2026-12-29', '2027-02-09', '2027-03-16']
        self.assertEqual(excluded, [v.dts[0].dt.date().isoformat() for v in event['EXDATE']])
        for value in event['EXDATE']:
            self.assertEqual('America/Chicago', value.params['TZID'])
            self.assertEqual('16:30', value.dts[0].dt.strftime('%H:%M'))
        for field in ['X-FAMILY-CHILDREN', 'ATTENDEE', 'ORGANIZER', 'URL', 'DESCRIPTION']:
            self.assertNotIn(field, event)
        combined = combine_calendars([calendar], ['Family Email Events'])
        feed = build_kitchen_feed(combined, now=pytz.UTC.localize(datetime(2026, 10, 18)), days=200)
        rows = [e for e in feed['events'] if e['summary'] == 'Religious Education']
        dates = {e['start'][:10] for e in rows}
        self.assertFalse(set(excluded) & dates)
        for expected in ['2026-11-17', '2026-12-01', '2027-01-05', '2027-02-02',
                         '2027-02-16', '2027-03-09', '2027-03-23']:
            self.assertIn(expected, dates)
        by_date = {e['start'][:10]: e for e in rows}
        self.assertEqual('2026-10-27T16:30:00-05:00', by_date['2026-10-27']['start'])
        self.assertEqual('2026-11-03T16:30:00-06:00', by_date['2026-11-03']['start'])
        self.assertEqual('2027-03-23T16:30:00-05:00', by_date['2027-03-23']['start'])
        self.assertTrue(all(e['end'][11:16] == '17:45' and e['children'] == [] for e in rows))

    def test_ote_fall_family_events_have_current_dates_and_times(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        events_by_uid = {
            str(event['UID']): event
            for event in calendar.walk('VEVENT')
        }

        expected = {
            'ote-community-service-20261007@paulsnider.net': (
                'PTO Community Service Activity - Madison, Will, Max',
                '2026-10-07T15:45:00-05:00',
                '2026-10-07T16:30:00-05:00',
            ),
            'ote-book-fair-family-night-20261013@paulsnider.net': (
                'Fall Book Fair Family Night - Madison, Will, Max',
                '2026-10-13T17:30:00-05:00',
                '2026-10-13T19:00:00-05:00',
            ),
            'ote-skate-party-20261023@paulsnider.net': (
                'PTO Skate Party - Madison, Will, Max',
                '2026-10-23T17:00:00-05:00',
                '2026-10-23T19:00:00-05:00',
            ),
            'ote-fall-class-parties-20261030@paulsnider.net': (
                'Fall Class Parties - Madison, Will, Max',
                '2026-10-30T14:55:00-05:00',
                '2026-10-30T15:25:00-05:00',
            ),
        }
        expected['will-kauffman-stadium-field-trip-20261105@paulsnider.net'] = (
            'Will: Kauffman Stadium Field Trip',
            '2026-11-05T09:00:00-06:00',
            '2026-11-05T14:00:00-06:00',
        )
        for uid, (summary, start, end) in expected.items():
            event = events_by_uid[uid]
            self.assertEqual(summary, str(event['SUMMARY']))
            self.assertEqual(start, event['DTSTART'].dt.isoformat())
            self.assertEqual(end, event['DTEND'].dt.isoformat())

        class_visit = events_by_uid[
            'madison-fall-book-fair-class-visit-20261014@paulsnider.net'
        ]
        self.assertEqual(
            'Madison: Fall Book Fair Class Visit',
            str(class_visit['SUMMARY']),
        )
        self.assertEqual('2026-10-14T11:00:00-05:00', class_visit['DTSTART'].dt.isoformat())
        self.assertEqual('America/Chicago', class_visit['DTSTART'].params['TZID'])
        self.assertNotIn('DTEND', class_visit)
        self.assertNotIn('DURATION', class_visit)
        self.assertIn('End time unpublished', str(class_visit['DESCRIPTION']))
        trip = events_by_uid['will-kauffman-stadium-field-trip-20261105@paulsnider.net']
        self.assertIn('approximately 2 PM', str(trip['DESCRIPTION']))

        # Exercise the real source through combining and kitchen expansion on
        # both sides of the November DST change; the book-fair hour is fallback.
        combined = combine_calendars([calendar], ['Family Email Events'])
        feed = build_kitchen_feed(
            combined, now=pytz.UTC.localize(datetime(2026, 10, 12)), days=30,
        )
        kitchen_expected = {
            'Madison: Fall Book Fair Class Visit': (
                '2026-10-14T11:00:00-05:00', '2026-10-14T12:00:00-05:00',
            ),
            'Fall Class Parties - Madison, Will, Max': (
                '2026-10-30T14:55:00-05:00', '2026-10-30T15:25:00-05:00',
            ),
            'Will: Kauffman Stadium Field Trip': (
                '2026-11-05T09:00:00-06:00', '2026-11-05T14:00:00-06:00',
            ),
        }
        for summary, (start, end) in kitchen_expected.items():
            matches = [e for e in feed['events'] if e['summary'] == summary]
            self.assertEqual(1, len(matches), summary)
            self.assertEqual(start, matches[0]['start'])
            self.assertEqual(end, matches[0]['end'])
            self.assertFalse(matches[0]['all_day'])

    def test_october_tutor_exclusions_and_party_correction(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        friday_uid = 'madison-tutor-fri-20260814@paulsnider.net'
        friday = [e for e in calendar.walk('VEVENT') if str(e['UID']) == friday_uid]
        self.assertEqual(2, len(friday))
        master = next(e for e in friday if 'RECURRENCE-ID' not in e)
        self.assertEqual('Tutoring', str(master['SUMMARY']))
        self.assertEqual('America/Chicago', master['EXDATE'].params['TZID'])
        self.assertEqual(
            ['2026-10-23T17:15:00-05:00', '2026-10-30T17:15:00-05:00'],
            [d.dt.isoformat() for d in master['EXDATE'].dts],
        )
        exception = next(e for e in friday if 'RECURRENCE-ID' in e)
        self.assertEqual('2026-10-09T15:15:00-05:00', exception['DTSTART'].dt.isoformat())
        self.assertEqual('2026-10-09T16:15:00-05:00', exception['DTEND'].dt.isoformat())
        self.assertEqual('2026-10-09T17:15:00-05:00', exception['RECURRENCE-ID'].dt.isoformat())
        combined = combine_calendars([calendar], ['Family Email Events'])
        feed = build_kitchen_feed(
            combined, now=pytz.UTC.localize(datetime(2026, 10, 8)), days=32,
        )
        friday_starts = [e['start'] for e in feed['events'] if e['summary'] in ('Tutoring', 'Madison: Tutor')]
        self.assertEqual([
            '2026-10-09T15:15:00-05:00', '2026-10-16T17:15:00-05:00',
            '2026-11-06T17:15:00-06:00',
        ], friday_starts)
        tuesday_starts = [e['start'] for e in feed['events'] if e['summary'] == 'Madison Tutor w/ Ava']
        self.assertEqual([
            '2026-10-13T19:15:00-05:00', '2026-10-20T19:15:00-05:00',
            '2026-10-27T19:15:00-05:00', '2026-11-03T19:15:00-06:00',
        ], tuesday_starts)
        party = next(e for e in calendar.walk('VEVENT')
                     if str(e['UID']) == 'max-birthday-party-lucy-20261017@paulsnider.net')
        self.assertEqual('Birthday Party', str(party['SUMMARY']))
        self.assertEqual('2026-10-17T12:30:00-05:00', party['DTSTART'].dt.isoformat())
        self.assertEqual('2026-10-17T14:00:00-05:00', party['DTEND'].dt.isoformat())
        self.assertEqual('Eagles Gymnastics', str(party['LOCATION']))
        rows = [e for e in feed['events'] if e['summary'] == str(party['SUMMARY'])]
        self.assertEqual(1, len(rows))
        self.assertEqual('2026-10-17T14:00:00-05:00', rows[0]['end'])
        self.assertEqual('Eagles Gymnastics', rows[0]['location'])

    def test_kitchen_prefers_family_override_over_ote_placeholder(self):
        calendar = Calendar()
        central = pytz.timezone('America/Chicago')

        school_event = Event()
        school_event.add('uid', 'ote-skate-placeholder')
        school_event.add('summary', 'PTO Skate Party')
        school_event.add('dtstart', datetime(2026, 10, 23).date())
        school_event.add('dtend', datetime(2026, 10, 24).date())
        school_event.add('location', 'Skate City Overland Park')
        school_event.add('x-source-calendar', 'Overland Trail Elementary')
        calendar.add_component(school_event)

        family_event = Event()
        family_event.add('uid', 'family-skate-override')
        family_event.add('summary', 'PTO Skate Party - Madison, Will, Max')
        family_event.add('dtstart', central.localize(datetime(2026, 10, 23, 17, 0)))
        family_event.add('dtend', central.localize(datetime(2026, 10, 23, 19, 0)))
        family_event.add('location', 'Skate City Overland Park')
        family_event.add('x-source-calendar', 'Family Email Events')
        calendar.add_component(family_event)

        feed = build_kitchen_feed(
            calendar,
            now=central.localize(datetime(2026, 10, 22, 8, 0)),
            days=3,
        )
        skate_events = [
            event for event in feed['events']
            if event['summary'].startswith('PTO Skate Party')
        ]
        self.assertEqual(1, len(skate_events))
        self.assertEqual('Family Email Events', skate_events[0]['source'])
        self.assertEqual(
            '2026-10-23T17:00:00-05:00',
            skate_events[0]['start'],
        )
        self.assertEqual(
            '2026-10-23T19:00:00-05:00',
            skate_events[0]['end'],
        )

    def test_kitchen_suppresses_stale_second_book_fair_family_night(self):
        calendar = Calendar()

        event = Event()
        event.add('uid', 'ote-stale-book-fair-family-night')
        event.add('summary', 'Fall Book Fair Family Night')
        event.add('dtstart', datetime(2026, 10, 14).date())
        event.add('dtend', datetime(2026, 10, 15).date())
        event.add('x-source-calendar', 'Overland Trail Elementary')
        calendar.add_component(event)

        feed = build_kitchen_feed(
            calendar,
            now=pytz.timezone('America/Chicago').localize(
                datetime(2026, 10, 13, 8, 0)
            ),
            days=3,
        )
        self.assertFalse(
            any(
                event['summary'] == 'Fall Book Fair Family Night'
                and event['start'].startswith('2026-10-14')
                for event in feed['events']
            )
        )

    def test_lowes_haunted_house_is_registered_for_all_three_kids(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        events_by_uid = {
            str(event['UID']): event
            for event in calendar.walk('VEVENT')
        }

        event = events_by_uid[
            'lowes-kids-club-haunted-house-20260912@paulsnider.net'
        ]
        self.assertEqual(
            "Lowe's Kids Club: Haunted House - Madison, Will, Max",
            str(event['SUMMARY']),
        )
        self.assertEqual(
            '2026-09-12T10:00:00-05:00',
            event['DTSTART'].dt.isoformat(),
        )
        self.assertEqual(
            '2026-09-12T13:00:00-05:00',
            event['DTEND'].dt.isoformat(),
        )
        self.assertEqual("Lowe's Home Improvement", str(event['LOCATION']))
        description = str(event['DESCRIPTION'])
        for detail in (
            'registered (3 children)',
            'confirmation email is the ticket',
            'QR code',
            'Workshop Captain',
        ):
            self.assertIn(detail, description)

    def test_bahama_bucks_benefit_is_shared_by_all_three_kids(self):
        calendar = load_local_calendar(EMAIL_EVENTS_PATH, 'Family Email Events')
        events_by_uid = {
            str(event['UID']): event
            for event in calendar.walk('VEVENT')
        }

        event = events_by_uid['bahama-bucks-ote-benefit-20260910@paulsnider.net']
        self.assertEqual(
            "Bahama Buck's Benefit for Overland Trail Elementary - "
            'Madison, Will, Max',
            str(event['SUMMARY']),
        )
        self.assertEqual(
            '2026-09-10T16:00:00-05:00',
            event['DTSTART'].dt.isoformat(),
        )
        self.assertEqual(
            '2026-09-10T20:00:00-05:00',
            event['DTEND'].dt.isoformat(),
        )
        self.assertEqual("Bahama Buck's", str(event['LOCATION']))
        self.assertEqual(
            "OTE spirit night at Bahama Buck's. Support Overland Trail "
            'Elementary.',
            str(event['DESCRIPTION']),
        )

    def test_deduplicates_same_source_occurrence_with_replacement_uid(self):
        combined = combine_calendars(
            [make_calendar('old-uid'), make_calendar('new-uid')],
            ['Max Soccer - Major Derek', 'Max Soccer - Major Derek'],
        )

        events = list(combined.walk('VEVENT'))

        self.assertEqual(1, len(events))
        self.assertEqual('new-uid', str(events[0]['UID']))
        self.assertEqual('Max Soccer: Practice', str(events[0]['SUMMARY']))

    def test_keeps_matching_occurrences_from_different_sources(self):
        combined = combine_calendars(
            [make_calendar('max-uid'), make_calendar('will-uid')],
            ['Max Soccer - Major Derek', 'Will Soccer'],
        )

        self.assertEqual(2, len(list(combined.walk('VEVENT'))))

    def test_preserves_recurrence_exception_with_master_uid(self):
        calendar = make_calendar('recurring-uid')
        exception = Event()
        central = pytz.timezone('America/Chicago')
        exception.add('uid', 'recurring-uid')
        exception.add('recurrence-id', central.localize(datetime(2026, 8, 25, 18, 0)))
        exception.add('dtstart', central.localize(datetime(2026, 8, 25, 18, 0)))
        exception.add('dtend', central.localize(datetime(2026, 8, 25, 19, 0)))
        exception.add('status', 'CANCELLED')
        calendar.add_component(exception)

        combined = combine_calendars([calendar], ['Family Email Events'])
        events = list(combined.walk('VEVENT'))
        recurrence_ids = [
            getattr(event.get('RECURRENCE-ID'), 'dt', None)
            for event in events
        ]

        self.assertEqual(2, len(events))
        self.assertEqual(1, recurrence_ids.count(None))
        self.assertEqual(
            ['2026-08-25T18:00:00-05:00'],
            [value.isoformat() for value in recurrence_ids if value],
        )

    def test_marks_date_only_events_for_strict_ical_parsers(self):
        calendar = Calendar.from_ical(
            b'BEGIN:VCALENDAR\r\n'
            b'VERSION:2.0\r\n'
            b'BEGIN:VEVENT\r\n'
            b'UID:all-day-event\r\n'
            b'SUMMARY:Tournament\r\n'
            b'DTSTART:20261016\r\n'
            b'DTEND:20261019\r\n'
            b'END:VEVENT\r\n'
            b'END:VCALENDAR\r\n'
        )

        combined = combine_calendars([calendar], ['Will Baseball'])
        event = list(combined.walk('VEVENT'))[0]

        self.assertEqual('DATE', event['DTSTART'].params['VALUE'])
        self.assertEqual('DATE', event['DTEND'].params['VALUE'])
        serialized = combined.to_ical()
        self.assertIn(b'DTSTART;VALUE=DATE:20261016', serialized)
        self.assertIn(b'DTEND;VALUE=DATE:20261019', serialized)

    def test_loads_only_requested_source_from_cached_combined_feed(self):
        cached = combine_calendars(
            [make_calendar('max-uid'), make_calendar('will-uid')],
            ['Max Soccer - Major Derek', 'Will Soccer'],
        )

        with tempfile.TemporaryDirectory() as directory:
            output_file = Path(directory) / 'combined.ics'
            output_file.write_bytes(cached.to_ical())

            fallback = load_cached_source_calendar(
                'Will Soccer',
                output_file=output_file,
            )

        events = list(fallback.walk('VEVENT'))
        self.assertEqual(1, len(events))
        self.assertEqual('will-uid', str(events[0]['UID']))


if __name__ == '__main__':
    unittest.main()
