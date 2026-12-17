# Personalized Study Planner

Version:
Python 3.14

Setup Instructions:

Dependency installation:
From the repository root:
pip install -r requirements.txt

Run the application:

From the repository root:

First, generate the Bayesian Network Model:
python model.py

Run without modifications to calendar:
python program.py

or

Run with modifications to calendar:
python program.py --write-calendar


## Google Calendar setup

To enable calendar integration:

- Create a Google Cloud project.
- Enable the Google Calendar API.
- Configure an OAuth consent screen.
- Add the Google account that will be used for calendar authorization to the OAuth consent screen's Test users list.
- Create an OAuth client ID for a Desktop application.
- Download the credentials JSON file.
- Place the file at profile/credentials.json.

Google account authorization is required the first time running the program (when modifying calendar).

## Tests
From the repository root, the command to run tests is:

python -m pytest

# File Structure
```text
profile/

tests/
    test_program.py

.gitignore
model.py
program.py
README.md
requirements.txt
```

- profile/: Contains Google Calendar OAuth files. Created automatically if it does not already exist.
- tests/test_program.py: Contains automated tests for individual functions and model behaviour.
- .gitignore: Files ignored when commiting to github.
- model.py: Constructs the Bayesian Network, defines its conditional probability distributions, validates the model, and exports it as model.pkl.
- program.py: Performs inference, calculates utility, generates daily recommendations, and optionally integrates with Google Calendar.
- requirements.txt: Python dependencies.

## Project Status
| Feature | Status |
|---|---|
| Bayesian Network | Complete | 
| Bayesian inference | Complete |
| Utility-based decisions | Complete |
| Student profiles | Complete |
| Custom student input | Complete |
| Daily study planning | Complete |
| Google Calendar integration | Complete |
| Automated testing | Complete |

## Known Limitations
- Model probabilities are manually specified.
- Mastery does not automatically update after study sessions.
- Utility weights are fixed.
- Calendar scheduling does not account for study breaks within sessions.

## Known Bugs
No known bugs at the time of submission.
