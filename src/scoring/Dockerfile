# Construir desde la raíz del repo:  docker build -f src/scoring/Dockerfile -t edumatch-scoring .
FROM python:3.12-slim
WORKDIR /app
COPY src/scoring/requirements.txt src/scoring/requirements.txt
RUN pip install --no-cache-dir -r src/scoring/requirements.txt
COPY src/__init__.py src/__init__.py
COPY src/scoring src/scoring
COPY data/dataset-ficticio-colegio data/dataset-ficticio-colegio
RUN python -m src.scoring.train && python -m src.scoring.equidad
EXPOSE 8000
CMD ["uvicorn", "src.scoring.api:app", "--host", "0.0.0.0", "--port", "8000"]
