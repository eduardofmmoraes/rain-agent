import re

class ErrorInjector:
    def __init__(self, words, sub_word):
        self.calls = 0
        self.words = words
        self.times = len(words)
        self.sub_word = sub_word

    def apply_error(self, query):
        if self.calls < self.times:
            alvo = self.words[self.calls % len(self.words)]
            query = re.sub(rf"\b{alvo}\b", self.sub_word, query, flags=re.IGNORECASE)
            self.calls += 1

        return query