"""Check every AI answer against the worker's own note.

The model proposes a value and quotes the words it relied on. Nothing is taken
on trust: each answer ends up in one of four groups.

  supported    the quote is in the note and the rules below agree -> filled in
  check        the quote is in the note but the rules cannot tell -> the worker decides
  unsupported  the quote is not in the note, or the note disagrees -> left blank
  missing      the model found nothing -> left blank

The rules read English, plus common Nigerian Pidgin and Hausa words. They are
deliberately cautious: a blank costs the worker one tap, a wrong value corrupts
a record.
"""
import re

FIELDS = ('household_code', 'households_visited', 'people_present', 'water_source', 'follow_up_required', 'follow_up_type')
WATER = ('borehole', 'tap', 'well', 'surface_water', 'rainwater', 'other', 'not_recorded')
FOLLOW_UP = ('health_education', 'administrative', 'other')
MAX_QUOTE = 200

UNITS = {w: n for n, w in enumerate('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split())}
TENS = {w: n * 10 for n, w in enumerate('twenty thirty forty fifty sixty seventy eighty ninety'.split(), 2)}
HAUSA = {'daya': 1, 'ɗaya': 1, 'biyu': 2, 'uku': 3, 'hudu': 4, 'huɗu': 4, 'biyar': 5, 'shida': 6, 'bakwai': 7, 'takwas': 8, 'tara': 9, 'goma': 10}
ENGLISH_NUMBER = r'\d{1,4}|(?:%s)(?:[\s-](?:%s))?|(?:%s)' % ('|'.join(TENS), '|'.join(list(UNITS)[1:10]), '|'.join(sorted(UNITS, key=len, reverse=True)))
HAUSA_NUMBER = r'\d{1,4}|' + '|'.join(HAUSA)


def rx(pattern): return re.compile(pattern, re.IGNORECASE)


CODE = rx(r'\bHH[-\s]?((?:[A-Z0-9]+-)*[A-Z0-9]*\d[A-Z0-9]*)\b')
HOUSE_NUMBER = rx(r'\b(?:house|household)\s+(?:number|no\.?)\s*(\d{1,4})\b')
SENTENCE = rx(r'(?:[^.!?;\n]|\.(?=\d))+')
CLAUSE = rx(r'(?:(?!\b(?:but|while|although|though|however|instead|now|so)\b)[^,:])+')
NEGATION = rx(r"\b(?:no|not|never|without|neither|nor|none|nobody|cannot|babu|ba|kada)\b|n't\b")
VISIT = rx(r'\b(?:visit(?:ed)?|went|reached|covered|called|ziyarci|ziyarta)\b')
FUTURE = rx(r'\b(?:next|last|ago|previously|tomorrow|will|plan(?:s|ned)?|should|must|please|follow[- ]?up)\b')
NOT_ACTUAL = rx(r'\b(?:expect(?:s|ed|ing)?|asked to|supposed|meant|hop(?:e|es|ed|ing)|intend(?:s|ed)?)\b')
PRESENCE = rx(r'\b(?:present|at home|around|met|saw|attend(?:ed|ance)|in the house|inside|dey house|dey home|dey around|suna nan|suna gida)\b')
POPULATION = rx(r'\b(?:live|lives|living|reside|residents?|family of|household of|total|each|per|every|slept|registered|absent|away)\b')
VAGUE_BEFORE = rx(r'(?:\b(?:of|of the|of these|or|and|to|about|approximately|at least|at most|almost|nearly|over|under|than|around)|\d\s*[-/])\s*$')
PEOPLE = r'(?:people|persons?|individuals|pipo|pesin|(?:family |household )?members)'
HOUSES = r'(?:households?|houses?|homes?)'
GAP = r'(?:\s+(?!(?:and|or|of|out|in|at|from|hundred|thousand|dozen|half|households?|houses?|homes?|people|persons?|individuals|pipo|pesin|members|adults?|children|men|women)\b)[a-z]+){0,2}?'

IN_USE = rx(r'\b(?:us(?:e|es|ed|ing)|fetch\w*|draw\w*|drink\w*|collect\w*|rel(?:y|ies)|daga|amfani|water source|sources? of water)\b|\bget(?:s|ting)?\s+(?:\w+\s+){0,2}water\b|\bwater\s+(?:\w+\s+){0,3}from\b')
NOT_IN_USE = rx(r"\b(?:broken?|broke|spoil(?:ed|t)?|damaged|faulty|stopped|no longer|used to|previously|formerly|dried|dry(?! season)|abandoned|closed|want(?:s|ed)?|need(?:s|ed)?|request(?:s|ed)?|ask(?:s|ed)?|hop(?:e|es|ing)|plan(?:s|ned)?|lalace)\b")
SOURCES = {
    'borehole': rx(r'\bbore[- ]?holes?\b|\bburtsatse\b'),
    'tap': rx(r'\btaps?\b|\bfamfo\b'),
    'well': rx(r'\b(?:a|the|open|dug|protected|unprotected|covered|uncovered|shallow|deep|their|own|compound|community|village|from|use|uses|used|using|public|nearby)\s+wells?\b(?![-\s]*(?:being|known|done|built|organi|maintained))|\bwells?\s+water\b|\bsource\W+(?:(?:is|was|a)\s+)*well\b|\brijiya\b|\brijiyar\b(?!\s+burtsatse)'),
    'surface_water': rx(r'\b(?:streams?|rivers?|ponds?|lakes?|surface water|kogi|rafi)\b'),
    'rainwater': rx(r'\brain\s?water\b|\bruwan sama\b'),
    'other': rx(r'\b(?:water )?(?:tankers?|vendors?)\b|\b(?:sachet|bottled) water\b|\bmai ruwa\b'),
}
OTHER_USERS = rx(r"\b(?:clinic|school|mosque|church|market|neighbou?rs?(?!'|s')|others?|some|most|many|at work)\b")
WATER_NOT_RECORDED = rx(r'\bwater\s+source\b[^.,;]{0,40}\b(?:not\s+(?:recorded|stated|known|asked)|unknown|unrecorded)\b')
WATER_WORD = rx(r'\b(?:water|ruwa|fetch\w*|drink\w*)\b')

RETURN = r"(?:follow(?:ed)?[- ]?ups?|(?:come|visit|check) (?:back|again)(?! (?:from|home|to the|to their))|(?:return|another|next|repeat) visit|revisit|dawo|komawa)"
FOLLOW = rx(r'\b' + RETURN + r'\b')
NO_FOLLOW = rx(r"\bno need (?:for (?:us|me|anyone) )?to " + RETURN + r"\b|(?:\b(?:no(?! one\b)|not|without|declined|refused|never)|n't)\s+(?:[\w']+\s+){0,3}?" + RETURN + r"\b|\bfollow[- ]?up\s+(?:\w+\s+){0,2}(?:not\s+(?:needed|required|requested|necessary)|unnecessary|declined|refused)\b")
UNSURE = rx(r'\b(?:not sure|unsure|unclear|unknown|maybe|may|might|can|if|whether|forget|during|previous|last|completed|done|not recorded|this (?:is|was))\b')
REASONS = {
    'health_education': rx(r'\b(?:health (?:education|talk)|hygiene|sanitation|safe water|water treatment|hand ?washing|nutrition)\b'),
    'administrative': rx(r'\b(?:administrative|registration|paperwork|forms?|documents?)\b'),
}


def plain(note):
    """Same length as the note, so positions still match."""
    return note.translate(str.maketrans('’‘“”–—\u00a0', '\'\'""-- '))


def parts(pattern, text, offset=0):
    return [(offset + m.start(), offset + m.end(), m.group()) for m in pattern.finditer(text) if m.group().strip()]


def number(word):
    word = word.lower()
    if word.isdigit(): return int(word)
    if word in HAUSA: return HAUSA[word]
    first, _, second = re.sub(r'[\s-]+', ' ', word).partition(' ')
    return TENS.get(first, UNITS.get(first, 0)) + UNITS.get(second, 0)


class Reading:
    """What the rules can establish from a note, without any AI."""

    def __init__(self, note):
        self.note, self.text = note, plain(note)
        self.found = {field: [] for field in FIELDS}   # (value, start, end)
        self.ruled_out = {field: set() for field in FIELDS}
        for s_start, s_end, sentence in parts(SENTENCE, self.text):
            clauses = parts(CLAUSE, sentence, s_start)
            for start, end, clause in clauses:
                self.counts(start, clause)
                self.water(start, end, clause, sentence)
                self.follow_up(start, end, clause)
            self.reasons(s_start, s_end, sentence)
        codes = {}
        for match in CODE.finditer(self.text):
            codes.setdefault('HH-' + match.group(1).upper(), match.span())
        self.add('household_code', *[(code, *span) for code, span in codes.items()])
        # Spoken notes often say "house number 53" where a form would have a code.
        self.house_numbers = {int(m.group(1)): m.span() for m in HOUSE_NUMBER.finditer(self.text)}
        if len(codes) + len(self.house_numbers) == 1 and not self.found['households_visited']:
            for start, end, clause in (c for s in parts(SENTENCE, self.text) for c in parts(CLAUSE, s[2], s[0])):
                visit = VISIT.search(clause)
                house = CODE.search(clause) or HOUSE_NUMBER.search(clause)
                if visit and house and not NEGATION.search(clause) and not FUTURE.search(clause):
                    self.add('households_visited', (1, start + visit.start(), start + house.end()))
                    break

    def add(self, field, *items): self.found[field].extend(items)

    def counts(self, start, clause):
        if NEGATION.search(clause) or NOT_ACTUAL.search(clause): return
        def scan(field, *patterns):
            for pattern in patterns:
                for match in rx(pattern).finditer(clause):
                    if not VAGUE_BEFORE.search(clause[:match.start()]):
                        self.add(field, (number(match.group('n')), start + match.start(), start + match.end()))
        english = rf'(?<![\w-])(?P<n>{ENGLISH_NUMBER})(?![\w-])'
        hausa = rf'\s+(?P<n>{HAUSA_NUMBER})\b(?!\s+sha\b)'
        if VISIT.search(clause) and not FUTURE.search(clause):
            scan('households_visited', english + GAP + rf'\s+{HOUSES}\b', r'\b(?:gidaje|gida)' + hausa)
        if PRESENCE.search(clause) and not POPULATION.search(clause):
            scan('people_present', english + GAP + rf'\s+{PEOPLE}\b', english + r'\s+(?:(?:were|was|are|is)\s+)?(?:present|at home)\b', r'\bmutane' + hausa)

    def water(self, start, end, clause, sentence):
        match = WATER_NOT_RECORDED.search(clause)
        if match:
            self.add('water_source', ('not_recorded', start + match.start(), start + match.end()))
            return
        blocked = NEGATION.search(clause) or NOT_IN_USE.search(clause)
        for source, pattern in SOURCES.items():
            if not pattern.search(clause): continue
            if blocked: self.ruled_out['water_source'].add(source)
            elif IN_USE.search(clause) and not OTHER_USERS.search(clause): self.add('water_source', (source, start, end))

    def follow_up(self, start, end, clause):
        if not FOLLOW.search(clause) or UNSURE.search(clause): return
        if NO_FOLLOW.search(clause): self.add('follow_up_required', (False, start, end))
        elif not NEGATION.search(clause): self.add('follow_up_required', (True, start, end))

    def reasons(self, start, end, sentence):
        if any(value is True and start <= s < end for value, s, _ in self.found['follow_up_required']):
            for reason, pattern in REASONS.items():
                match = pattern.search(sentence)
                if match: self.add('follow_up_type', (reason, start + match.start(), start + match.end()))

    def values(self, field): return {value for value, _, _ in self.found[field]}

    def quote(self, start, end): return self.note[start:end].strip(' \t\r\n,;:')

    def locate(self, quote):
        """Find the model's quote in the note, ignoring case, spacing and outer punctuation."""
        if not isinstance(quote, str): return None
        words = plain(quote).strip(' \t\r\n"\'.,;:!?').split()
        if not words or len(quote) > MAX_QUOTE: return None
        match = re.search(r'(?<!\w)' + r'\s+'.join(map(re.escape, words)) + r'(?!\w)', self.text, re.IGNORECASE)
        return match.span() if match else None


def well_formed(field, value):
    if field == 'household_code': return isinstance(value, str) and re.fullmatch(r'HH-[A-Za-z0-9-]{1,30}', value) is not None
    if field == 'households_visited': return type(value) is int and 1 <= value <= 1000
    if field == 'people_present': return type(value) is int and 0 <= value <= 100
    if field == 'follow_up_required': return type(value) is bool
    return isinstance(value, str) and value in (WATER if field == 'water_source' else FOLLOW_UP)


def answer(status, value=None, evidence=None, reason=None):
    return {'status': status, 'value': value, 'evidence': evidence, 'reason': reason}


def judge(reading, field, item):
    """Decide what happens to one proposed value."""
    if not isinstance(item, dict): item = {'value': item, 'evidence': None}
    value, found = item.get('value'), reading.values(field)
    if field == 'household_code' and isinstance(value, str): value = value.strip().upper()
    if value is None or value == '': return answer('missing', reason='The AI did not find this in your note.')
    if not well_formed(field, value): return answer('unsupported', reason='The AI gave an answer this field cannot hold.')
    span = reading.locate(item.get('evidence'))
    if value in found:
        spots = [(s, e) for v, s, e in reading.found[field] if v == value]
        overlaps = span and any(span[0] < e and s < span[1] for s, e in spots)
        evidence = reading.quote(*(span if overlaps else spots[0]))
        if len(found) == 1: return answer('supported', value, evidence)
        return answer('check', value, evidence, 'Your note has more than one possible answer.')
    if field == 'household_code' and not found and re.fullmatch(r'HH-\d+', value) and int(value[3:]) in reading.house_numbers:
        return answer('check', value, reading.quote(*reading.house_numbers[int(value[3:])]), 'You gave a house number, not a full code.')
    if value in reading.ruled_out[field]: return answer('unsupported', reason='Your note suggests this is not in use.')
    if found: return answer('unsupported', reason='Your note says something different.')
    if span is None: return answer('unsupported', reason='The AI could not point to words in your note.')
    evidence = reading.quote(*span)
    if field == 'household_code': return answer('unsupported', reason='This code is not in your note.')
    if field == 'water_source' and not (SOURCES.get(value) and SOURCES[value].search(evidence)) and not WATER_WORD.search(evidence):
        return answer('unsupported', reason='The words the AI used are not about water.')
    return answer('check', value, evidence, 'The AI may be reading between the lines.')


def review(note, proposal):
    """Judge a full set of proposed values against the note."""
    reading = Reading(note)
    result = {field: judge(reading, field, proposal.get(field)) for field in FIELDS}
    required, kind = result['follow_up_required'], result['follow_up_type']
    if kind['value'] is not None:
        if required['value'] is not True: result['follow_up_type'] = answer('missing', reason='Only needed when there is a follow-up.')
        elif required['status'] == 'check': kind.update(status='check', reason=kind['reason'] or required['reason'])
    return result


def read_without_ai(note):
    """Backup for when the model's reply is unreadable: only what the rules can prove."""
    reading = Reading(note)
    proposal = {}
    for field in FIELDS:
        if len(reading.values(field)) == 1:
            value, start, end = reading.found[field][0]
            proposal[field] = {'value': value, 'evidence': reading.quote(start, end)}
    return proposal or None
