# backend/embeddings.py
from sentence_transformers import SentenceTransformer
import pandas as pd
import pickle
import os

MODEL_NAME = 'all-MiniLM-L6-v2'
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_CSV = os.path.join(BASE_DIR, '..', 'data', 'project.csv')
OUTPUT = os.path.join(BASE_DIR, 'embeddings.pkl')

if __name__ == '__main__':
    df = pd.read_csv(PROJECT_CSV, low_memory=False)
    docs = (df['projectName'].fillna('') + '. ' + df.get('projectSummary', pd.Series(['']*len(df))).fillna('')).tolist()
    model = SentenceTransformer(MODEL_NAME)
    embeddings = model.encode(docs, show_progress_bar=True)
    with open(OUTPUT, 'wb') as f:
        pickle.dump({'ids': df['id'].tolist(), 'emb': embeddings, 'docs': docs}, f)
    print('Wrote embeddings to', OUTPUT)
