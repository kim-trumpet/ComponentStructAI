# test_search.py
from core.course_indexer import CourseIndexer

indexer = CourseIndexer()
query = "Раскольников"
results = indexer.search(query, top_k=3)

print(f"🔍 Запрос: '{query}'")
print(f"✅ Найдено: {len(results)} результатов\n")

for i, chunk in enumerate(results, 1):
    text = chunk['text'][:200] + "..." if len(chunk['text']) > 200 else chunk['text']
    source = chunk['meta'].get('title', '?')
    print(f"{i}. [{source}]")
    print(f"   {text}\n")