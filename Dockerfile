FROM python:3.14-slim

WORKDIR /app
COPY server.py board_solver.py lexicon_search.py lexicon_store.py tile_rules.py ./
COPY index.html dictionary.html board.html styles.css app.js dictionary.js board.js word-result.js lexicon-picker.js ./

USER 65534:65534
CMD ["python", "-B", "server.py", "--host", "0.0.0.0"]
