# config.py
import os
from transformers import pipeline

def extract_keywords_and_cities(resume_path):
    # 加载预训练的命名实体识别模型
    nlp = pipeline("ner", model="dbmdz/bert-large-cased-finetuned-conll03-english")

    # 读取简历文本
    with open(resume_path, 'r', encoding='utf-8') as f:
        resume_text = f.read()

    # 使用模型提取实体
    entities = nlp(resume_text)

    # 提取关键词和城市
    keywords = set()
    cities = set()
    for entity in entities:
        if entity['entity'] == 'I-PER' or entity['entity'] == 'B-PER':
            keywords.add(entity['word'])
        elif entity['entity'] == 'I-LOC' or entity['entity'] == 'B-LOC':
            cities.add(entity['word'])

    return list(keywords), list(cities)

# 读取上传的简历文件
resume_path = "data/resume.txt"
KEYWORDS, CITIES = extract_keywords_and_cities(resume_path)
OUTPUT_PATH = "data/jobs.json"
