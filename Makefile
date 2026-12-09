-include .env
export

.PHONY: install build run dev-api dev-web test e2e clean samples tailor-demo

install:
	pip install -r backend/requirements.txt
	cd frontend && npm install

build:
	cd frontend && npm run build

run: build
	cd backend && uvicorn app.main:app --port 8000

dev-api:
	cd backend && uvicorn app.main:app --port 8000 --reload

dev-web:
	cd frontend && npm run dev

test:
	cd backend && python -m pytest -q

e2e: build
	python scripts/e2e_check.py

clean:
	rm -rf frontend/dist backend/verified_picks.db backend/.pytest_cache

samples:
	python samples/make_samples.py

tailor-demo: samples
	cd backend && python -m app.tailor ../samples/sample_resume_aarav.pdf ../samples/sample_jd_infilect.pdf --company Infilect --role "Full Stack Development Intern" --out ../samples/out
