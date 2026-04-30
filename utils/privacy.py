import re
from typing import Dict, Tuple

def anonymize_text(text: str) -> Tuple[str, Dict[str, str]]:
    mapping = {}
    date_pattern = r'\d{4}[-/]\d{1,2}[-/]\d{1,2}'
    for i, match in enumerate(re.findall(date_pattern, text)):
        placeholder = f'[DATE-{i}]'
        mapping[placeholder] = match
    text = re.sub(date_pattern, lambda m, i=iter(range(100)): f'[DATE-{next(i)}]', text)
    persons = ['张三', '李四', '王五', '晓敏']
    for i, person in enumerate(persons):
        if person in text:
            placeholder = f'[PERSON-{i}]'
            mapping[placeholder] = person
            text = text.replace(person, placeholder)
    return text, mapping

def deanonymize_text(text: str, mapping: Dict[str, str]) -> str:
    for k, v in mapping.items():
        text = text.replace(k, v)
    return text
