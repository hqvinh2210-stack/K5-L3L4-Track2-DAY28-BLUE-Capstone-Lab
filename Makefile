PYTHON ?= python
A_ONLY ?= 0

.PHONY: models up verify stop status test
models:
	$(PYTHON) -m scripts.lab models
up:
	$(PYTHON) -m scripts.lab up --a-only $(A_ONLY)
verify:
	$(PYTHON) -m scripts.lab verify --a-only $(A_ONLY)
stop:
	$(PYTHON) -m scripts.lab stop
status:
	$(PYTHON) -m scripts.lab status
test:
	$(PYTHON) -m scripts.lab test
