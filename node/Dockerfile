FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ipfs_node ./ipfs_node
EXPOSE 8000
CMD ["uvicorn", "ipfs_node.main:app", "--host", "0.0.0.0", "--port", "8000"]
