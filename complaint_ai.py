import math
import re
from collections import Counter, defaultdict


CATEGORY_EXAMPLES = [
    ("Water is leaking from the ceiling and the pipe is broken", "Maintenance"),
    ("The bathroom tap is leaking and the drain is blocked", "Maintenance"),
    ("The room fan and light are not working", "Maintenance"),
    ("There is no water in the bathroom today", "Maintenance"),
    ("The door hinge and cupboard handle are broken", "Maintenance"),
    ("The washroom is dirty and needs cleaning", "Cleanliness"),
    ("Garbage has not been collected from the corridor", "Cleanliness"),
    ("The kitchen and dining area are very unclean", "Cleanliness"),
    ("There are pests and rubbish near the hostel bins", "Cleanliness"),
    ("The common room smells bad and the floor is dirty", "Cleanliness"),
    ("Loud music is disturbing us after quiet hours", "Noise"),
    ("Students are shouting in the corridor late at night", "Noise"),
    ("There is constant noise from a room during study time", "Noise"),
    ("A party is making too much noise after midnight", "Noise"),
    ("Repeated loud sounds are keeping residents awake", "Noise"),
    ("A stranger entered behind me and I feel unsafe", "Safety"),
    ("Someone threatened a student near the hostel gate", "Safety"),
    ("The emergency exit is blocked and this feels dangerous", "Safety"),
    ("The main security gate lock is broken", "Safety"),
    ("A suspicious person is wandering around resident rooms", "Safety"),
    ("Please tell me the Wi-Fi password", "Other"),
    ("I would like information about laundry opening hours", "Other"),
    ("Please consider adding more vegetarian meals to the menu", "Other"),
    ("Can we have a quiet study room in the hostel", "Other"),
    ("I have a question about the common room schedule", "Other"),
]

PRIORITY_EXAMPLES = [
    ("There is smoke and a fire in the hostel kitchen", "High"),
    ("Sparks are coming from exposed electrical wires", "High"),
    ("Water is flooding the room from a burst pipe", "High"),
    ("A resident has a medical emergency and needs urgent help", "High"),
    ("Someone threatened me and I am in immediate danger", "High"),
    ("A stranger entered behind me and I feel unsafe", "High"),
    ("Someone is following me and I feel unsafe", "High"),
    ("Someone is trying to enter my room right now", "High"),
    ("There is smoke and the emergency alarm is sounding", "High"),
    ("There is a strong gas smell near the kitchen", "High"),
    ("The emergency exit is blocked during an alarm", "High"),
    ("The broken main gate lock leaves residents exposed", "High"),
    ("The room light is not working", "Medium"),
    ("The bathroom tap is leaking slowly", "Medium"),
    ("The toilet drain is blocked and needs repair", "Medium"),
    ("Garbage has not been collected for several days", "Medium"),
    ("The fan is broken and the room is uncomfortable", "Medium"),
    ("Loud music continues after quiet hours", "Medium"),
    ("The washroom needs cleaning and has pests", "Medium"),
    ("The door hinge is broken and needs maintenance", "Medium"),
    ("Please share the Wi-Fi password", "Low"),
    ("I would like to ask about laundry hours", "Low"),
    ("Please consider a different dining hall menu", "Low"),
    ("Can the common room schedule be posted", "Low"),
    ("I have a suggestion for a quiet study room", "Low"),
    ("The cupboard handle is loose but still usable", "Low"),
    ("There is noise from a room but no urgent issue", "Low"),
    ("Could someone clean the common room when convenient", "Low"),
]

STOP_WORDS = {
    "a", "an", "and", "are", "at", "be", "can", "from", "i", "in",
    "is", "it", "me", "my", "of", "on", "or", "the", "there", "to",
    "we", "with"
}


def _tokens(text):
    return [
        token for token in re.findall(r"[a-z0-9]+", text.lower())
        if token not in STOP_WORDS
    ]


class NaiveBayesTextClassifier:
    def __init__(self, examples, alpha=1.0):
        self.alpha = alpha
        self.document_counts = Counter()
        self.term_counts = defaultdict(Counter)
        self.total_terms = Counter()
        self.vocabulary = set()

        for text, label in examples:
            terms = _tokens(text)
            self.document_counts[label] += 1
            self.term_counts[label].update(terms)
            self.total_terms[label] += len(terms)
            self.vocabulary.update(terms)

    def predict(self, text):
        terms = _tokens(text)
        vocabulary_size = max(len(self.vocabulary), 1)
        total_documents = sum(self.document_counts.values())
        log_scores = {}

        for label, document_count in self.document_counts.items():
            score = math.log(document_count / total_documents)
            denominator = self.total_terms[label] + self.alpha * vocabulary_size
            for term, count in Counter(terms).items():
                numerator = self.term_counts[label][term] + self.alpha
                score += count * math.log(numerator / denominator)
            log_scores[label] = score

        highest_score = max(log_scores.values())
        probabilities = {
            label: math.exp(score - highest_score)
            for label, score in log_scores.items()
        }
        total_probability = sum(probabilities.values())
        label = max(probabilities, key=probabilities.get)
        confidence = probabilities[label] / total_probability
        return label, confidence


category_model = NaiveBayesTextClassifier(CATEGORY_EXAMPLES)
priority_model = NaiveBayesTextClassifier(PRIORITY_EXAMPLES)

DEPARTMENTS = {
    "Maintenance": "Maintenance",
    "Cleanliness": "Housekeeping",
    "Noise": "Warden",
    "Safety": "Security",
    "Other": "Hostel Office"
}


def classify_complaint(description):
    category, category_confidence = category_model.predict(description)
    priority, priority_confidence = priority_model.predict(description)

    return {
        "category": category,
        "category_confidence": category_confidence,
        "priority": priority,
        "priority_confidence": priority_confidence,
        "department": DEPARTMENTS[category]
    }
