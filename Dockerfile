FROM python:3.10-slim
WORKDIR /modron

COPY requirements-app.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements-app.txt -c constraints.txt

RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-small-en-v1.5')"
ENV HF_HUB_OFFLINE=1
ENV APP_ENV=live

COPY . .

EXPOSE 8000
CMD ["chainlit", "run", "app/app.py", "--host", "0.0.0.0", "--port", "8000", "--headless"]