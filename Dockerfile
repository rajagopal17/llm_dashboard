FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application code + baked-in LLM background knowledge (playbooks).
COPY app/ ./app/
COPY knowledge/ ./knowledge/
COPY entrypoint.sh .

# Strip any CRLF (repo may be checked out on Windows) and make the entrypoint executable.
RUN sed -i 's/\r$//' entrypoint.sh && chmod +x entrypoint.sh

# source/ and data/ are provided at runtime as volumes (see docker-compose.yml).
EXPOSE 8000
ENTRYPOINT ["./entrypoint.sh"]
