#!/usr/bin/env python3
"""
Combine all Snider family calendars into a single .ics file.
Fetches remote calendars and merges with local calendars.
Enhanced with robust error handling, retry logic, and fallback mechanisms.
"""

import requests
from icalendar import Calendar, Event, Timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from datetime import date, datetime, time as datetime_time, timedelta
from dateutil.rrule import rruleset, rrulestr
import pytz
import sys
import time
import logging
import os
import re
import json
from pathlib import Path

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('calendar_combiner.log')
    ]
)
logger = logging.getLogger(__name__)

# Test mode - use public calendars instead of private ones
# Default to production unless explicitly enabled via env.
TEST_MODE = os.getenv('CALENDAR_TEST_MODE', '').lower() in ('1', 'true', 'yes')

# Maps known source calendar names to (kid, sport) for SUMMARY normalization.
CALENDAR_LABEL_MAP = {
    'Will Soccer':                     ('Will',    'Soccer'),
    'Will Soccer - Vipers FC U8B':     ('Will',    'Soccer'),
    'Will Baseball':                   ('Will',    'Baseball'),
    'Will Indoor Soccer':              ('Will',    'Indoor Soccer'),
    'Max Soccer - Major Derek':         ('Max',     'Soccer'),
    'Madison Futsal':                  ('Madison', 'Futsal'),
    'Will Basketball': ('Will', 'Basketball'),
    'Madison Basketball': ('Madison', 'Basketball'),
    'Max Basketball': ('Max', 'Basketball'),
}

# Manual corrections for upstream feeds that omit venue data. Keep this narrow:
# for Will Soccer, the "@ Name" suffix is an opponent, not a reliable location.
EVENT_LOCATION_OVERRIDES = {
    'Will Soccer': {
        '8a705895-8e4c-40fb-8328-2b9610a92c0d': {
            'location': 'Scheels Field 9N',
            'reason': 'manual-user-correction',
        },
    },
}

SCHEELS_LOCATION_MARKERS = (
    '13700 switzer',
    'scheels',
    "scheel's",
    'overland park soccer complex',
)

FIELD_DIRECTIONS = {
    'N': 'N',
    'NORTH': 'N',
    'S': 'S',
    'SOUTH': 'S',
    'E': 'E',
    'EAST': 'E',
    'W': 'W',
    'WEST': 'W',
    'NE': 'NE',
    'NORTHEAST': 'NE',
    'NW': 'NW',
    'NORTHWEST': 'NW',
    'SE': 'SE',
    'SOUTHEAST': 'SE',
    'SW': 'SW',
    'SOUTHWEST': 'SW',
}

# Test calendars (public, reliable sources)
TEST_CALENDARS = [
    {
        'name': 'US Holidays',
        'url': 'https://www.calendarlabs.com/icalendar/holidays/United_States/US_Holidays.ics'  # Working URL
    },
    {
        'name': 'Test Calendar 2 - Simulated Timeout',
        'url': 'https://httpbin.org/delay/35'  # Will timeout (longer than our 30s timeout)
    },
    {
        'name': 'Broken URL Test',
        'url': 'https://example.com/broken-calendar.ics'  # Should fail gracefully
    },
    {
        'name': 'GitHub Pages Test',
        'url': 'https://pauljsnider.github.io/paulsnidernet/family/madison-futsal-2025-26.ics'
    }
]

# Production calendars that belong in the shared family ICS feed. Some feeds
# are private; do not print, expose, or replace their URLs without the owner's
# explicit direction.
PRODUCTION_CALENDARS = [
    {
        'name': 'Family Email Events',
        'path': 'family/family-email-events.ics'
    },
    {
        'name': 'SignUpGenius Sign Ups',
        'path': 'family/signupgenius-events.ics'
    },
    {
        'name': 'Will Soccer',
        'url': 'https://api.team-manager.gc.com/ics-calendar-documents/user/d12bc6ff-2ff0-4fcd-890f-50c83aa3b6fb.ics?teamId=0cf68eb5-b320-471e-a29b-a0f68f64e73e&token=ecfa94300ded39b32f4a2738a3d321449f3fb22ff19102c3ff0578701a4d5876'
    },
    {
        'name': 'Will Soccer - Vipers FC U8B',
        'url': 'webcal://api.team-manager.gc.com/ics-calendar-documents/user/d12bc6ff-2ff0-4fcd-890f-50c83aa3b6fb.ics?teamId=5cfc9702-f394-4b13-b2fb-a0a57ac91ab5&token=e1049d5027e89435f3ae8974d4df02b10d75adc72597ad6cd0471d413d5836f0',
    },
    {
        'name': 'Will Baseball',
        'url': 'https://api.team-manager.gc.com/ics-calendar-documents/user/d12bc6ff-2ff0-4fcd-890f-50c83aa3b6fb.ics?teamId=8062a71b-b128-4aa5-bd73-ff686c22d8f6&token=a1bcfb01283407a3f79afdf9bbf5d7400714d67542caca0738910db13ee9f70d',
        'urls': [
            'https://api.team-manager.gc.com/ics-calendar-documents/user/d12bc6ff-2ff0-4fcd-890f-50c83aa3b6fb.ics?teamId=8062a71b-b128-4aa5-bd73-ff686c22d8f6&token=a1bcfb01283407a3f79afdf9bbf5d7400714d67542caca0738910db13ee9f70d',
            'https://api.team-manager.gc.com/ics-calendar-documents/user/d12bc6ff-2ff0-4fcd-890f-50c83aa3b6fb.ics?teamId=628804f9-1e56-439b-b8f6-af42fb098e41&token=3f19b930ec1be351e60daf351471939c971ad0ed8e3afeef0df61df083464de3',
            'https://api.team-manager.gc.com/ics-calendar-documents/user/d12bc6ff-2ff0-4fcd-890f-50c83aa3b6fb.ics?teamId=c45e0ec5-1799-4f7f-b056-f76e7407e1ff&token=5812ab0e4cd7dedf7b8efdb635a3ddf197f486f3a1632898e1f1c31858e2d6bc'
        ]
    },
    {
        'name': 'TeamSnap Events (Madison + Max + Will)',
        'url': 'http://ical-cdn.teamsnap.com/user_schedule/b5988130-ea96-0139-1e25-4201ac1c001c.ics'
    },
    {
        'name': 'Will Indoor Soccer',
        'url': 'https://calendar.playmetrics.com/calendars/c237/t434992/p0/tA6AECF4E/f/calendar.ics'
    },
    {
        'name': 'Max Soccer - Major Derek',
        'url': 'https://ssprodst.blob.core.windows.net/calendars/445/106163.ics'
    },
]

PRIVATE_BASKETBALL_SOURCES = {
    'Will Basketball': 'WILL_BASKETBALL_ICS_URL',
    'Madison Basketball': 'MADISON_BASKETBALL_ICS_URL',
    'Max Basketball': 'MAX_BASKETBALL_ICS_URL',
}
PRODUCTION_CALENDARS.extend(
    {'name': name, 'url_env': env_name}
    for name, env_name in PRIVATE_BASKETBALL_SOURCES.items()
)

# These sources are deliberately excluded from family-calendar-combined.ics.
# They are fetched server-side and merged only into kitchen-events.json, which
# lets the kitchen display show the school and family schedules together
# without changing the shared family calendar used elsewhere.
KITCHEN_ONLY_PRODUCTION_CALENDARS = [
    {
        'name': 'Overland Trail Elementary',
        'url': 'https://ote.bluevalleyk12.org/fs/calendar-manager/events.ics?calendar_ids[]=23'
    },
]

# Choose calendars based on mode
CALENDARS = TEST_CALENDARS if TEST_MODE else PRODUCTION_CALENDARS
KITCHEN_ONLY_CALENDARS = [] if TEST_MODE else KITCHEN_ONLY_PRODUCTION_CALENDARS

REPOSITORY_ROOT = Path(__file__).parent.parent
OUTPUT_FILE = REPOSITORY_ROOT / 'family' / 'family-calendar-combined.ics'
KITCHEN_OUTPUT_FILE = REPOSITORY_ROOT / 'family' / 'kitchen-events.json'
KITCHEN_FEED_DAYS = 42
KITCHEN_TIMEZONE = pytz.timezone('America/Chicago')

# Request configuration
REQUEST_CONFIG = {
    'timeout': 30,
    'retries': 3,
    'retry_delay': 2,  # seconds
    'headers': {
        'User-Agent': 'Mozilla/5.0 (compatible; CalendarCombiner/1.0)',
        'Accept': 'text/calendar,text/plain,*/*'
    }
}

def infer_teamsnap_label(summary, description):
    """Return (kid, sport) inferred from TeamSnap event text, or (None, None)."""
    text = f"{summary} {description}".lower()

    kid = None
    if any(k in text for k in ['prek', 'pre-k', 'prekindergarten', 'max snider', 'u6', 'under 6', 'freeman', 'spring 2026']):
        kid = 'Max'
    elif 'kindergarten' in text:
        kid = 'Max'
    elif any(k in text for k in ['jr current', 'wildcats softball', '4th grade girls']):
        kid = 'Madison'
    elif any(k in text for k in ['wildcats', 'u10', 'under 10', '4th grade', '9-10']):
        kid = 'Madison'
    elif any(k in text for k in ['mustangs', 'ote cougars', 'first grade boys']):
        kid = 'Will'
    elif ('1st grade' in text or 'first grade' in text) and ('bball' in text or 'basketball' in text):
        kid = 'Will'

    sport = None
    if 'futsal' in text:
        sport = 'Futsal'
    elif 'soccer' in text:
        sport = 'Soccer'
    elif 'softball' in text:
        sport = 'Softball'
    elif 'baseball' in text:
        sport = 'Baseball'
    elif 'basketball' in text or 'bball' in text:
        sport = 'Basketball'
    elif 'football' in text:
        sport = 'Football'

    return kid, sport


def label_event_summary(component, source_name):
    """Prefix SUMMARY with '<Kid> <Sport>: ' and preserve original in X-ORIGINAL-SUMMARY."""
    if 'X-ORIGINAL-SUMMARY' in component:
        return  # already labeled — idempotent

    original = str(component.get('SUMMARY', '') or '').strip()
    if not original:
        return

    kid, sport = None, None
    if source_name in CALENDAR_LABEL_MAP:
        kid, sport = CALENDAR_LABEL_MAP[source_name]
    elif source_name and 'teamsnap' in source_name.lower():
        description = str(component.get('DESCRIPTION', '') or '')
        kid, sport = infer_teamsnap_label(original, description)

    if not kid:
        return

    prefix = f"{kid} {sport}" if sport else kid
    component.add('x-original-summary', original)
    del component['SUMMARY']
    component.add('summary', f"{prefix}: {original}")


def normalize_scheels_field_code(text):
    """Return a compact field code like '9N' from short field text."""
    cleaned = re.sub(r'\s+', ' ', str(text or '')).strip()
    if not cleaned or len(cleaned) > 80:
        return None

    match = re.search(
        r'(?:scheels?\s*)?(?:complex\s*)?(?:field\s*)?#?\s*'
        r'(?P<number>\d{1,2})\s*'
        r'(?P<direction>northwest|northeast|southwest|southeast|north|south|east|west|nw|ne|sw|se|n|s|e|w)\b',
        cleaned,
        re.IGNORECASE,
    )
    if not match:
        return None

    direction = FIELD_DIRECTIONS.get(match.group('direction').upper())
    if not direction:
        return None
    return f"{int(match.group('number'))}{direction}"


def is_scheels_location(location):
    normalized = str(location or '').lower()
    return any(marker in normalized for marker in SCHEELS_LOCATION_MARKERS)


def improve_scheels_field_location(component, source_name):
    """Use short GameChanger field descriptions to make Scheels locations useful."""
    if source_name != 'Will Soccer':
        return

    description = str(component.get('DESCRIPTION', '') or '')
    field_code = normalize_scheels_field_code(description)
    if not field_code:
        return

    location = str(component.get('LOCATION', '') or '')
    if location and not is_scheels_location(location):
        return

    if 'LOCATION' in component:
        del component['LOCATION']
    component.add('location', f"Scheels Field {field_code}")
    component.add('x-derived-location', 'description-field-code')


def apply_event_location_override(component, source_name):
    """Apply explicit location corrections for events with incomplete source data."""
    overrides = EVENT_LOCATION_OVERRIDES.get(source_name, {})
    uid = str(component.get('UID', '') or '').strip()
    override = overrides.get(uid)
    if not override:
        return

    location = str(override.get('location', '') or '').strip()
    if not location:
        return

    if 'LOCATION' in component:
        del component['LOCATION']
    component.add('location', location)
    component.add('x-location-override', override.get('reason', 'manual'))


def normalize_date_only_event_properties(component):
    """Mark date-only values explicitly for strict iCalendar parsers."""
    for property_name in ('DTSTART', 'DTEND', 'RECURRENCE-ID'):
        property_value = component.get(property_name)
        decoded_value = getattr(property_value, 'dt', None)
        if isinstance(decoded_value, date) and not isinstance(decoded_value, datetime):
            property_value.params['VALUE'] = 'DATE'


def fetch_calendar(url, name):
    """Fetch a calendar from a URL with robust error handling and retries."""
    logger.info(f"Fetching {name}")
    if not url:
        logger.warning('Source secret not configured for %s; using cached events', name)
        return None
    
    last_error = None
    
    # Convert webcal:// to https://
    if url.startswith('webcal://'):
        url = url.replace('webcal://', 'https://')
        logger.info(f"Converted webcal:// to https://")

    for attempt in range(REQUEST_CONFIG['retries']):
        try:
            logger.debug(f"Attempt {attempt + 1} for {name}")
            
            response = requests.get(
                url, 
                timeout=REQUEST_CONFIG['timeout'],
                headers=REQUEST_CONFIG['headers']
            )
            
            # Check HTTP status
            response.raise_for_status()
            logger.info(f"HTTP {response.status_code} for {name}")
            
            # Validate content type
            content_type = response.headers.get('content-type', '').lower()
            if 'text/calendar' not in content_type and 'text/plain' not in content_type:
                logger.warning(f"Unexpected content type for {name}: {content_type}")
            
            # Try to parse calendar
            try:
                cal = Calendar.from_ical(response.text)
                
                # Count events
                event_count = sum(1 for component in cal.walk() if component.name == "VEVENT")
                logger.info(f"✓ {name}: {event_count} events loaded successfully")
                return cal
                
            except Exception as parse_error:
                logger.error(f"Failed to parse {name}: {type(parse_error).__name__}")
                
                # If parsing fails, try to find the actual ICS content
                content_text = response.text
                if 'BEGIN:VCALENDAR' in content_text:
                    # Extract actual ICS content (handles wrapped responses like r.jina.ai)
                    start_marker = content_text.find('BEGIN:VCALENDAR')
                    cleaned_content = content_text[start_marker:]
                    
                    try:
                        cal = Calendar.from_ical(cleaned_content)
                        event_count = sum(1 for component in cal.walk() if component.name == "VEVENT")
                        logger.info(f"✓ {name}: {event_count} events (after content normalization)")
                        return cal
                    except Exception as retry_parse_error:
                        logger.error(f"Still failed to parse normalized {name}: {type(retry_parse_error).__name__}")
                
                raise parse_error

        except requests.exceptions.Timeout:
            last_error = f"Timeout for {name} (attempt {attempt + 1})"
            logger.warning(last_error)
            
        except requests.exceptions.ConnectionError as e:
            last_error = f"Connection error for {name}: {type(e).__name__}"
            logger.warning(last_error)
            
        except requests.exceptions.HTTPError as e:
            if e.response is not None:
                status_code = e.response.status_code
                reason = e.response.reason
                last_error = f"HTTP error for {name}: {status_code} {reason}"
                logger.warning(last_error)
                
                # Don't retry 4xx errors (except 429 rate limiting)
                if 400 <= status_code < 500 and status_code != 429:
                    break
            else:
                last_error = f"HTTP error for {name}: No response object"
                logger.warning(last_error)
                
        except Exception as e:
            last_error = f"Unexpected error for {name}: {type(e).__name__}"
            logger.error(last_error)
        
        # Wait before retry (except on last attempt)
        if attempt < REQUEST_CONFIG['retries'] - 1:
            time.sleep(REQUEST_CONFIG['retry_delay'])
    
    # All attempts failed
    logger.error(f"✗ Failed to fetch {name}: {last_error}")
    return None


def load_local_calendar(path, name):
    """Load a checked-in calendar source without a network request."""
    source_path = Path(path)
    if not source_path.is_absolute():
        source_path = REPOSITORY_ROOT / source_path

    try:
        calendar = Calendar.from_ical(source_path.read_bytes())
    except Exception as error:
        logger.error(f"✗ Failed to load local calendar {name}: {error}")
        return None

    event_count = sum(1 for component in calendar.walk() if component.name == "VEVENT")
    logger.info(f"✓ {name}: {event_count} local events loaded successfully")
    return calendar


def load_cached_source_calendar(source_name, output_file=OUTPUT_FILE):
    """Load one source's last-known events from the existing combined feed."""
    if not output_file.exists():
        return None

    try:
        existing = Calendar.from_ical(output_file.read_bytes())
    except Exception as error:
        logger.warning(f"Could not read cached combined calendar: {error}")
        return None

    cached = Calendar()
    event_count = 0
    for component in existing.walk('VEVENT'):
        if str(component.get('X-SOURCE-CALENDAR', '') or '').strip() != source_name:
            continue
        cached.add_component(component)
        event_count += 1

    if event_count == 0:
        return None

    add_calendar_timezones(cached, [existing])

    logger.warning(
        f"Using {event_count} cached events for {source_name} after live fetch failure"
    )
    return cached


def expand_calendar_sources(calendars):
    """Expand calendars with multiple source URLs into individual fetch units."""
    expanded = []

    for calendar in calendars:
        if calendar.get('path'):
            expanded.append({
                'name': calendar['name'],
                'base_name': calendar['name'],
                'path': calendar['path'],
            })
            continue

        if calendar.get('url_env'):
            # Keep the source present when unconfigured so cached events survive.
            expanded.append({'name': calendar['name'], 'base_name': calendar['name'],
                             'url': os.environ.get(calendar['url_env'])})
            continue

        urls = calendar.get('urls') or [calendar.get('url')]
        urls = [url for url in urls if url]

        for index, url in enumerate(urls, start=1):
            source_name = calendar['name']
            if len(urls) > 1:
                source_name = f"{calendar['name']} (source {index})"
            expanded.append({
                'name': source_name,
                'base_name': calendar['name'],
                'url': url
            })

    return expanded

def add_calendar_timezones(calendar, source_calendars):
    """Include one definition for every TZID, including recurrence exceptions.

    Preserve provider-specific definitions. For sources with only an IANA
    identifier, include transitions from 1970 through 2100; the scheduled
    publisher regenerates these from the installed time-zone database.
    Unknown identifiers must not silently publish an ambiguous calendar.
    """
    definitions = {}
    for source in source_calendars:
        if source is not None:
            for timezone in source.walk('VTIMEZONE'):
                definitions[str(timezone['TZID'])] = timezone

    referenced = set()
    for name, value in calendar.property_items():
        tzid = getattr(value, 'params', {}).get('TZID')
        if tzid:
            referenced.add(str(tzid))

    timezones = []
    for tzid in sorted(referenced):
        if tzid in definitions:
            timezones.append(definitions[tzid])
            continue
        try:
            zone = ZoneInfo(tzid)
        except ZoneInfoNotFoundError as error:
            raise ValueError('No time-zone definition for TZID: ' + tzid) from error
        definition = Timezone.from_tzinfo(
            zone, tzid=tzid, first_date=date(1970, 1, 1), last_date=date(2100, 1, 1),
        )
        # ical.js 2.2.1 (used by events.html) reads only the first value of a
        # VTIMEZONE RDATE property. Separate properties retain every transition
        # for that client as well as standards-compliant calendar subscribers.
        for observance in definition.subcomponents:
            dates = observance.pop('RDATE', None)
            if dates is not None:
                for value in dates.dts:
                    observance.add('rdate', value.dt)
        timezones.append(definition)

    # Put definitions before the events that reference them for calendar clients.
    calendar.subcomponents[0:0] = timezones


# Keep meeting access information out of both the shared feed and the
# display's public schedule. Match decoded fields after iCalendar unfolding.
MEETING_ACCESS = re.compile(
    r"teams\.(?:microsoft\.com|live\.com|cloud\.microsoft)"
    r"|(?:[\w.-]+\.)?zoom\.us/(?:j|my)/|meet\.google\.com/"
    r"|\b(?:meeting[ \t]+id|passcode)[ \t]*:", re.IGNORECASE
)
PRIVATE_EVENT_FIELDS = {
    'ATTENDEE', 'ORGANIZER', 'CONFERENCE', 'X-MICROSOFT-ONLINEMEETINGURL',
    'X-MICROSOFT-SKYPETEAMSMEETINGURL',
}


def strip_meeting_access(event):
    for key in list(event.keys()):
        value = event[key]
        values = value if isinstance(value, list) else [value]
        if key in PRIVATE_EVENT_FIELDS or (key in {'DESCRIPTION', 'LOCATION', 'URL'}
                and any(MEETING_ACCESS.search(str(item)) for item in values)):
            del event[key]


def combine_calendars(calendars, source_names=None):
    """Combine multiple calendars into one with detailed statistics."""
    logger.info("Combining calendars...")

    if source_names is None:
        source_names = [None] * len(calendars)

    # Create a new calendar
    combined = Calendar()
    combined.add('prodid', '-//Snider Family//Combined Calendar//EN')
    combined.add('version', '2.0')
    combined.add('x-wr-calname', 'Snider Family Calendar - Combined')
    combined.add('x-wr-timezone', 'America/Chicago')
    combined.add('x-wr-caldesc', 'Combined calendar with all Snider family events')

    # Add metadata about the combine operation
    combined.add('x-combine-timestamp', datetime.now(pytz.UTC).isoformat())
    combined.add('x-combine-mode', 'test' if TEST_MODE else 'production')

    total_events = 0
    event_components = []
    event_by_identity = {}
    ordered_identities = []
    event_source_map = {}  # (uid, recurrence-id) -> source_name
    duplicate_count = 0
    calendars_processed = 0

    for i, (cal_data, source_name) in enumerate(zip(calendars, source_names)):
        if cal_data is None:
            logger.warning(f"Skipping calendar {i+1} (failed to load)")
            continue

        calendars_processed += 1
        calendar_events = 0

        # Extract events from this calendar
        for component in cal_data.walk():
            if component.name == "VEVENT":
                if source_name in PRIVATE_BASKETBALL_SOURCES:
                    # Publish schedule fields only, never provider notes or links.
                    allowed = {'UID', 'SUMMARY', 'DTSTART', 'DTEND', 'DURATION',
                               'DTSTAMP', 'LAST-MODIFIED', 'SEQUENCE', 'STATUS',
                               'LOCATION', 'TRANSP', 'RRULE', 'RDATE', 'EXDATE',
                               'RECURRENCE-ID', 'X-ORIGINAL-SUMMARY'}
                    for key in list(component.keys()):
                        if key.upper() not in allowed:
                            del component[key]
                    component.subcomponents = []
                normalize_date_only_event_properties(component)
                if source_name:
                    label_event_summary(component, source_name)
                    improve_scheels_field_location(component, source_name)
                    apply_event_location_override(component, source_name)
                strip_meeting_access(component)
                uid = component.get('uid')
                if uid:
                    identity = event_identity_key(component)
                    if identity in event_by_identity:
                        duplicate_count += 1
                        # Later sources override earlier ones so fresher GameChanger
                        # subscriptions can correct stale event details.
                        event_by_identity[identity] = component
                        if source_name:
                            event_source_map[identity] = source_name
                        continue

                    event_by_identity[identity] = component
                    ordered_identities.append(identity)
                    if source_name:
                        event_source_map[identity] = source_name
                else:
                    if source_name:
                        component['x-source-calendar'] = source_name
                    event_components.append(component)

                total_events += 1
                calendar_events += 1

        logger.info(f"Calendar {i+1}: {calendar_events} events added")

    for identity in ordered_identities:
        component = event_by_identity[identity]
        if identity in event_source_map:
            component['x-source-calendar'] = event_source_map[identity]
        event_components.append(component)

    # Some providers publish the same occurrence under a replacement UID.
    # Keep the latest copy when source, title, start, and end are identical.
    deduplicated_components = []
    seen_occurrences = set()
    for component in reversed(event_components):
        occurrence_key = event_occurrence_key(component)
        if occurrence_key and occurrence_key in seen_occurrences:
            duplicate_count += 1
            continue
        if occurrence_key:
            seen_occurrences.add(occurrence_key)
        deduplicated_components.append(component)
    deduplicated_components.reverse()

    for component in deduplicated_components:
        combined.add_component(component)

    add_calendar_timezones(combined, calendars)

    logger.info(f"✓ Combined {total_events} total events from {calendars_processed} calendars")
    if duplicate_count > 0:
        logger.info(f"  - Removed {duplicate_count} duplicate events")
    
    return combined


def event_identity_key(component):
    """Return an iCalendar identity that preserves recurrence exceptions."""
    uid = str(component.get('UID', '') or '').strip()
    recurrence_id = component.get('RECURRENCE-ID')
    if not recurrence_id:
        return (uid, '')

    recurrence_value = getattr(recurrence_id, 'dt', recurrence_id)
    normalized_recurrence = (
        recurrence_value.isoformat()
        if hasattr(recurrence_value, 'isoformat')
        else str(recurrence_value)
    )
    return (uid, normalized_recurrence)


def event_occurrence_key(component):
    """Return a source-scoped key for semantically identical event occurrences."""
    source_name = str(component.get('X-SOURCE-CALENDAR', '') or '').strip()
    summary = re.sub(r'\s+', ' ', str(component.get('SUMMARY', '') or '')).strip()
    start = component.get('DTSTART')
    end = component.get('DTEND')

    if not source_name or not summary or not start:
        return None

    start_value = getattr(start, 'dt', start)
    end_value = getattr(end, 'dt', end) if end else ''

    return (
        source_name,
        summary,
        start_value.isoformat() if hasattr(start_value, 'isoformat') else str(start_value),
        end_value.isoformat() if hasattr(end_value, 'isoformat') else str(end_value),
    )


# Kitchen display feed -------------------------------------------------------
#
# The kitchen display is intentionally a very small, old-browser-friendly
# static page.  Expanding recurring events here keeps recurrence rules and
# iCalendar parsing out of the iPad mini 2's Safari runtime.

def _as_timezone_aware(value):
    """Return a timezone-aware datetime in the kitchen's local timezone."""
    if isinstance(value, date) and not isinstance(value, datetime):
        return KITCHEN_TIMEZONE.localize(datetime.combine(value, datetime_time.min))
    if value.tzinfo is None:
        return KITCHEN_TIMEZONE.localize(value)
    return value.astimezone(KITCHEN_TIMEZONE)


def _component_datetime(component, property_name, fallback=None):
    """Read a DTSTART/DTEND-like property while preserving date-only values."""
    property_value = component.get(property_name)
    if property_value is None:
        return fallback
    return getattr(property_value, 'dt', property_value)


def _event_duration(component, start_value):
    end_value = _component_datetime(component, 'DTEND')
    if end_value is not None:
        return _as_timezone_aware(end_value) - _as_timezone_aware(start_value)
    if isinstance(start_value, date) and not isinstance(start_value, datetime):
        return timedelta(days=1)
    return timedelta(hours=1)


def _recurrence_key(value):
    """Create a stable key for recurrence IDs and generated occurrences."""
    return _as_timezone_aware(value).isoformat()


def _recurrence_dates(component, property_name):
    """Read every date in both repeated and comma-separated properties."""
    properties = component.get(property_name, [])
    if not isinstance(properties, list):
        properties = [properties]
    for property_value in properties:
        for value in property_value.dts:
            yield value.dt


def kitchen_event_children(component, source_name):
    """Explicit membership beats title hints; aggregate source labels prove nothing."""
    allowed = ('Madison', 'Will', 'Max')
    explicit = component.get('X-FAMILY-CHILDREN')
    if explicit is not None:
        requested = {name.strip() for name in str(explicit).split(',')}
        return [name for name in allowed if name in requested]
    source_children = {
        'Will Soccer': ['Will'], 'Will Soccer - Vipers FC U8B': ['Will'],
        'Will Baseball': ['Will'], 'Will Indoor Soccer': ['Will'],
        'Max Soccer - Major Derek': ['Max'], "Madison's Futsal": ['Madison'],
        'Madison Futsal': ['Madison'],
        'Will Basketball': ['Will'], 'Madison Basketball': ['Madison'],
        'Max Basketball': ['Max'],
    }
    if source_name in source_children:
        return source_children[source_name][:]
    # Match only the event title, never the aggregate TeamSnap source name.
    title = str(component.get('SUMMARY', '') or '').lower()
    import re
    memberships = {
        'Madison': r'\bmadison\b|\b(?:jr|junior) current\b|\bwildcats softball\b',
        'Will': r'(?:^| - |, )will(?:[:,]|$)|\bwill snider\b|\bmustangs\b|\bvipers fc\b',
        'Max': r'\bmax\b|\bmajor derek\b',
    }
    matches = [name for name in allowed if re.search(memberships[name], title)]
    if matches:
        return matches
    if source_name == 'Overland Trail Elementary' and re.search(r'no school|carnival|book fair family night|skate party|conferences|community service|picture day', title) and not re.search(r'staff|faculty', title):
        return list(allowed)
    return source_children.get(source_name, [])[:]


def _kitchen_event(component, start_value, duration, source_name):
    """Convert one event occurrence into the compact public kitchen schema."""
    all_day = isinstance(start_value, date) and not isinstance(start_value, datetime)
    if all_day:
        end_value = start_value + duration
        start_text = start_value.isoformat()
        end_text = end_value.isoformat()
        sort_value = _as_timezone_aware(start_value)
    else:
        start_value = _as_timezone_aware(start_value)
        end_value = start_value + duration
        start_text = start_value.isoformat()
        end_text = end_value.isoformat()
        sort_value = start_value

    return {
        'summary': str(component.get('SUMMARY', '') or '').strip(),
        'start': start_text,
        'end': end_text,
        'all_day': all_day,
        'location': str(component.get('LOCATION', '') or '').strip(),
        'source': source_name,
        'children': kitchen_event_children(component, source_name),
        '_sort_value': sort_value,
    }


def _event_is_visible(event, window_start, window_end):
    """Keep current and upcoming events within the feed's display window."""
    return event['_sort_value'] < window_end and event['_sort_value'] >= window_start


def build_kitchen_feed(calendar, now=None, days=KITCHEN_FEED_DAYS):
    """Return the next display-ready occurrences from a combined calendar.

    This supports the weekly and other RFC 5545 recurrence rules generated by
    the calendar providers, applies cancellation exceptions, and deliberately
    excludes descriptions and attendee data from the display feed.
    """
    if now is None:
        now = datetime.now(KITCHEN_TIMEZONE)
    else:
        now = _as_timezone_aware(now)

    window_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    window_end = window_start + timedelta(days=days)
    masters = []
    exceptions_by_uid = {}
    orphan_exceptions = []

    for component in calendar.walk('VEVENT'):
        start_value = _component_datetime(component, 'DTSTART')
        if start_value is None:
            continue

        recurrence_id = _component_datetime(component, 'RECURRENCE-ID')
        if recurrence_id is None:
            masters.append(component)
            continue

        uid = str(component.get('UID', '') or '').strip()
        if not uid:
            orphan_exceptions.append(component)
            continue
        exceptions_by_uid.setdefault(uid, {})[_recurrence_key(recurrence_id)] = component

    events = []
    for component in masters:
        if str(component.get('STATUS', '') or '').upper() == 'CANCELLED':
            continue

        uid = str(component.get('UID', '') or '').strip()
        source_name = str(component.get('X-SOURCE-CALENDAR', '') or '').strip()
        start_value = _component_datetime(component, 'DTSTART')
        duration = _event_duration(component, start_value)
        recurrence_rule = component.get('RRULE')

        if recurrence_rule is None and 'RDATE' not in component and 'EXDATE' not in component:
            event = _kitchen_event(component, start_value, duration, source_name)
            if _event_is_visible(event, window_start, window_end):
                events.append(event)
            continue

        try:
            # ZoneInfo retains local wall time when a rule crosses DST; a
            # localized pytz datetime otherwise keeps its initial UTC offset.
            rule_start = start_value
            if not isinstance(rule_start, datetime) or rule_start.tzinfo is None:
                rule_start = _as_timezone_aware(rule_start)
            zone_name = getattr(rule_start.tzinfo, 'zone', None)
            if zone_name:
                try:
                    rule_start = rule_start.astimezone(ZoneInfo(zone_name))
                except ZoneInfoNotFoundError:
                    pass  # Keep provider-defined zones in their original form.
            recurrence = rruleset()
            recurrence.rdate(rule_start)
            if recurrence_rule is not None:
                rule_text = recurrence_rule.to_ical().decode('utf-8')
                recurrence.rrule(rrulestr(rule_text, dtstart=rule_start))
            for value in _recurrence_dates(component, 'RDATE'):
                recurrence.rdate(_as_timezone_aware(value))
            for value in _recurrence_dates(component, 'EXDATE'):
                recurrence.exdate(_as_timezone_aware(value))
            occurrences = recurrence.between(window_start - duration, window_end, inc=True)
        except (TypeError, ValueError) as error:
            logger.warning('Could not expand recurrence for %s: %s', uid, error)
            continue

        for occurrence in occurrences:
            occurrence_key = _recurrence_key(occurrence)
            exception = exceptions_by_uid.get(uid, {}).get(occurrence_key)
            if exception is not None:
                if str(exception.get('STATUS', '') or '').upper() == 'CANCELLED':
                    continue
                exception_start = _component_datetime(exception, 'DTSTART', occurrence)
                exception_duration = _event_duration(exception, exception_start)
                event = _kitchen_event(
                    exception,
                    exception_start,
                    exception_duration,
                    str(exception.get('X-SOURCE-CALENDAR', '') or '').strip() or source_name,
                )
            else:
                occurrence_start = occurrence.date() if isinstance(start_value, date) and not isinstance(start_value, datetime) else occurrence
                event = _kitchen_event(component, occurrence_start, duration, source_name)

            if _event_is_visible(event, window_start, window_end):
                events.append(event)

    for component in orphan_exceptions:
        if str(component.get('STATUS', '') or '').upper() == 'CANCELLED':
            continue
        start_value = _component_datetime(component, 'DTSTART')
        event = _kitchen_event(
            component,
            start_value,
            _event_duration(component, start_value),
            str(component.get('X-SOURCE-CALENDAR', '') or '').strip(),
        )
        if _event_is_visible(event, window_start, window_end):
            events.append(event)

    deduplicated = {}
    for event in events:
        key = (event['summary'], event['start'], event['end'], event['location'], event['source'])
        deduplicated[key] = event

    # Prefer explicit family corrections over same-day OTE live placeholders.
    family_school_sources = {'Family Email Events', 'Overland Trail Elementary'}
    stale_ote_occurrences = {
        ('fall book fair family night', '2026-10-14'),
    }
    family_school_events = []
    family_school_positions = {}
    family_suffixes = (' - Madison, Will, Max', ' - Will, Max')
    for event in deduplicated.values():
        source = event['source']
        if source not in family_school_sources:
            family_school_events.append(event)
            continue

        normalized_summary = event['summary'].strip()
        if (
            source == 'Overland Trail Elementary'
            and (normalized_summary.lower(), event['start'][:10]) in stale_ote_occurrences
        ):
            continue
        for suffix in family_suffixes:
            if normalized_summary.lower().endswith(suffix.lower()):
                normalized_summary = normalized_summary[:-len(suffix)].rstrip()
                break
        # A family copy and the school's closure label describe the same
        # all-day closure only when the complete date range matches. Keep
        # different durations (or timed events) separate.
        if event['all_day'] and re.match(r'^no school\b', normalized_summary, re.I):
            semantic_key = ('no school', event['start'], event['end'])
        else:
            semantic_key = (normalized_summary.lower(), event['start'][:10])
        existing_index = family_school_positions.get(semantic_key)
        if existing_index is None:
            family_school_positions[semantic_key] = len(family_school_events)
            family_school_events.append(event)
            continue

        existing = family_school_events[existing_index]
        if source == 'Family Email Events' and existing['source'] != 'Family Email Events':
            family_school_events[existing_index] = event

    ordered_events = sorted(
        family_school_events,
        key=lambda event: (event['_sort_value'], event['summary']),
    )
    for event in ordered_events:
        del event['_sort_value']

    return {
        'generated_at': now.isoformat(),
        'timezone': 'America/Chicago',
        'events': ordered_events,
    }


def write_kitchen_feed(calendar, output_file=KITCHEN_OUTPUT_FILE, source_health=None):
    """Write the display feed as static JSON for the kitchen page."""
    feed = build_kitchen_feed(calendar)
    if source_health is not None:
        feed['source_health'] = source_health
        feed['complete'] = all(source['status'] == 'live' for source in source_health)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(feed, indent=2) + '\n', encoding='utf-8')
    logger.info(
        '✓ Kitchen display feed written to %s (%s events)',
        output_file,
        len(feed['events']),
    )

def main():
    """Main function to fetch and combine all calendars."""
    print("=" * 80)
    print("Snider Family Calendar Combiner (Enhanced Version)")
    print("=" * 80)
    print(f"Mode: {'TEST' if TEST_MODE else 'PRODUCTION'}")
    expanded_calendars = expand_calendar_sources(CALENDARS)
    print(f"Calendars to process: {len(expanded_calendars)}")
    print()

    success_count = 0
    failure_count = 0

    # Fetch the sources that belong in the shared family ICS calendar.
    calendars = []
    source_names = []
    source_health = []
    for i, cal_info in enumerate(expanded_calendars):
        print(f"\n[{i+1}/{len(expanded_calendars)}] Processing: {cal_info['name']}")
        if cal_info.get('path'):
            cal = load_local_calendar(cal_info['path'], cal_info['name'])
        else:
            cal = fetch_calendar(cal_info['url'], cal_info['name'])
        live_fetch_succeeded = cal is not None

        if cal is None and not TEST_MODE:
            cal = load_cached_source_calendar(cal_info['base_name'])

        source_health.append({'name': cal_info['base_name'],
                              'status': 'live' if live_fetch_succeeded else ('cached' if cal is not None else 'unavailable')})

        calendars.append(cal)
        source_names.append(cal_info['base_name'])

        if live_fetch_succeeded:
            success_count += 1
        else:
            failure_count += 1

    # Fetch sources that are only for the kitchen display. Do not fall back
    # to family-calendar-combined.ics here: keeping OTE out of that shared
    # file is the point of this separate source group.
    kitchen_calendars = list(calendars)
    kitchen_source_names = list(source_names)
    kitchen_expanded_calendars = expand_calendar_sources(KITCHEN_ONLY_CALENDARS)
    if kitchen_expanded_calendars:
        print(f"\nKitchen-only calendars to process: {len(kitchen_expanded_calendars)}")
    for i, cal_info in enumerate(kitchen_expanded_calendars):
        print(f"\n[kitchen {i + 1}/{len(kitchen_expanded_calendars)}] Processing: {cal_info['name']}")
        if cal_info.get('path'):
            cal = load_local_calendar(cal_info['path'], cal_info['name'])
        else:
            cal = fetch_calendar(cal_info['url'], cal_info['name'])

        kitchen_calendars.append(cal)
        kitchen_source_names.append(cal_info['base_name'])
        source_health.append({'name': cal_info['base_name'], 'status': 'live' if cal is not None else 'unavailable'})

    print("\n" + "=" * 50)
    print(f"SUMMARY: {success_count} successful, {failure_count} failed")
    print("=" * 50 + "\n")

    # Combine calendars (even if some failed)
    combined = combine_calendars(calendars, source_names)
    kitchen_combined = combine_calendars(kitchen_calendars, kitchen_source_names)

    # Write to output file
    try:
        OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

        with open(OUTPUT_FILE, 'wb') as f:
            f.write(combined.to_ical())

        file_size = OUTPUT_FILE.stat().st_size
        logger.info(f"✓ Combined calendar written to {OUTPUT_FILE} ({file_size:,} bytes)")
        write_kitchen_feed(kitchen_combined, source_health=source_health)
        
        if TEST_MODE:
            print(f"\n📁 Test file created: {OUTPUT_FILE}")
            print("   - Check the file to verify the combining logic works")
            print("   - Set CALENDAR_TEST_MODE=0 to use production calendars")
        
    except Exception as e:
        logger.error(f"Failed to write output file: {e}")
        return 1

    print("\n" + "=" * 80)
    
    # Return non-zero exit code if all calendars failed
    return 1 if success_count == 0 else 0

if __name__ == '__main__':
    exit_code = main()
    sys.exit(exit_code)
