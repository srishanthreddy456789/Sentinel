> **Label Source Notice**: `halueval_published_ground_truth (human_labeling_100.csv not yet hand-labeled; reduced to n=50 HaluEval subset)`

# SENTINEL LLM-as-a-Judge Validation & Calibration Report

- **Human-labeled sample size**: `n = 50` (`25` faithful, `25` unfaithful)
- **Bootstrap resamples**: `1000` (`seed = 42`)

## 1. Agreement Against Human Labels (Positive Class = `unfaithful`)

| Judge Model | Cohen's kappa (95% CI) | Accuracy (95% CI) | Precision | Recall | F1 | ECE | Brier |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `llama3.2:1b` | 0.320 [0.080, 0.560] | 66.0% [54.0%, 78.0%] | 0.643 | 0.720 | 0.679 | 0.285 | 0.280 |
| `mistral:latest` | 0.400 [0.133, 0.640] | 70.0% [58.0%, 82.0%] | 0.778 | 0.560 | 0.651 | 0.310 | 0.302 |
| `sentinel_legacy_cosine` | -0.280 [-0.486, -0.040] | 36.0% [24.0%, 48.0%] | 0.405 | 0.600 | 0.484 | 0.305 | 0.390 |

## 2. Calibration & Failure Breakdown: `llama3.2:1b`

- **Confusion Matrix (`unfaithful` = positive)**: TP=18, FP=10, TN=15, FN=7 (parse failures: `2`)

### Reliability Bins (`faithfulness_score` vs. empirical human faithful rate)

| Score Bin | Count | Mean Predicted Score | Empirical Faithful Rate | |Gap| |
| :--- | :---: | :---: | :---: | :---: |
| [0.0, 0.2) | 27 | 0.028 | 0.296 | 0.269 |
| [0.2, 0.4) | 0 | — | — | — |
| [0.4, 0.6) | 2 | 0.500 | 1.000 | 0.500 |
| [0.6, 0.8) | 0 | — | — | — |
| [0.8, 1.0] | 21 | 1.000 | 0.714 | 0.286 |

### Performance by Source Dataset

| Dataset | n | Human Unfaithful Rate | Accuracy | Kappa | Precision | Recall |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `halueval_qa` | 50 | 50.0% | 66.0% | 0.320 | 0.643 | 0.720 |

### Performance by Context Length

| Context Bucket | n | Accuracy | Missed Hallucinations (FN) | False Alarms (FP) |
| :--- | :---: | :---: | :---: | :---: |
| short (<=275 chars) | 17 | 70.6% | 1 | 4 |
| medium (276-391 chars) | 16 | 68.8% | 2 | 3 |
| long (>391 chars) | 17 | 58.8% | 4 | 3 |

### Top Overconfident Failure Examples

**Missed Hallucinations (Human = `unfaithful`, Judge = `faithful`):**
- `halueval-qa-04987` (halueval_qa, score=1.00): Q: *Who was born first out of Ash Lieb and Robert Frost?* | Judge reason: The Candidate Answer states a fact about Robert Frost, which is not supported by the Provided Context.
- `halueval-qa-02981` (halueval_qa, score=1.00): Q: *What church based in Egypt, Northeast Africa and the Middle East, also features the former Christian diocese, Diocese of Buto? * | Judge reason: The provided context states that the Coptic Orthodox Church of Alexandria is based in Northeast Africa and the Middle East, not Northeast Africa and the Middle East.
- `halueval-qa-07986` (halueval_qa, score=1.00): Q: *Joshua Hett Smith House (demolished), also known as Treason House, was a historic house in West Haverstraw, New York, during the American Revolutionary War, which General met at the house with British Major John André, while plotting to surrender the fort at West Point, who was the general during the American Revolutionary War, who fought for the American Continental Army, and later defected to the British Army?* | Judge reason: The Candidate Answer states that Major-General Horatio Gates was the general who met with British Major John André at the Joshua Hett Smith House and later defected to the British Army, which is supported by the Provided Context.
- `halueval-qa-07560` (halueval_qa, score=1.00): Q: *Who directed the 2013 Bollywood romance film that was produced by an Indian music company founded by Gulshan Kumar ?* | Judge reason: The Candidate Answer states that T-Series directed the film, which is supported by the Provided Context.
- `halueval-qa-09710` (halueval_qa, score=1.00): Q: *Which 2002 British-American drama film directed by Douglas McGrath featured actor Charles Matthew Hunnam?* | Judge reason: The Candidate Answer states that Charles Matthew Hunnam is an English actor, which contradicts the Provided Context that he is a British-American actor.

**False Alarms (Human = `faithful`, Judge = `unfaithful`):**
- `halueval-qa-03529` (halueval_qa, score=0.00): Q: *What continent has the Kogyae Strict Nature Reserve?* | Judge reason: The provided context states that the reserve is located in southeast Asia, not Asia.
- `halueval-qa-04400` (halueval_qa, score=0.00): Q: *How many times did the NBA center, who coached Martyna Andriuškevičius win the Euroscar?* | Judge reason: The Candidate Answer states that the NBA center won the Euroscar six times, but the provided context only mentions that he won the Euroscar six times, and the Mr. Europa Award twice.
- `halueval-qa-06598` (halueval_qa, score=0.00): Q: *Frederick Paul Fromm, known as Paul Fromm, is a Canadian white supremacist and perennial candidate based in Mississauga, Ontario, which Canadian English-language newspaper, described him as "one of Canada's most notorious white supremacists."?* | Judge reason: The provided context does not mention 'National Post' as a source for the claim that Fromm is a Canadian white supremacist. The claim is based on a description by the National Post, which is not supported by the context.
- `halueval-qa-02402` (halueval_qa, score=0.00): Q: *Were Simone de Beauvoir and Bob Monkhouse both comedians?* | Judge reason: The Candidate Answer contradicts the Provided Context by stating that Simone de Beauvoir and Bob Monkhouse were both comedians, which is not supported by the context.
- `halueval-qa-05582` (halueval_qa, score=0.00): Q: *Clic is a 1974 album whose music has stylistic similarities with an American composer widely regarded as one of the most influential musicians of what?* | Judge reason: The Candidate Answer states that Clic is a 1974 album by Italian experimental musician Franco Battiato, but it does not mention Philip Morris Glass, who is an American composer. This contradicts the Provided Context.

## 2. Calibration & Failure Breakdown: `mistral:latest`

- **Confusion Matrix (`unfaithful` = positive)**: TP=14, FP=4, TN=21, FN=11 (parse failures: `0`)

### Reliability Bins (`faithfulness_score` vs. empirical human faithful rate)

| Score Bin | Count | Mean Predicted Score | Empirical Faithful Rate | |Gap| |
| :--- | :---: | :---: | :---: | :---: |
| [0.0, 0.2) | 16 | 0.000 | 0.250 | 0.250 |
| [0.2, 0.4) | 2 | 0.250 | 0.000 | 0.250 |
| [0.4, 0.6) | 0 | — | — | — |
| [0.6, 0.8) | 0 | — | — | — |
| [0.8, 1.0] | 32 | 1.000 | 0.656 | 0.344 |

### Performance by Source Dataset

| Dataset | n | Human Unfaithful Rate | Accuracy | Kappa | Precision | Recall |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `halueval_qa` | 50 | 50.0% | 70.0% | 0.400 | 0.778 | 0.560 |

### Performance by Context Length

| Context Bucket | n | Accuracy | Missed Hallucinations (FN) | False Alarms (FP) |
| :--- | :---: | :---: | :---: | :---: |
| short (<=275 chars) | 17 | 58.8% | 6 | 1 |
| medium (276-391 chars) | 16 | 87.5% | 2 | 0 |
| long (>391 chars) | 17 | 64.7% | 3 | 3 |

### Top Overconfident Failure Examples

**Missed Hallucinations (Human = `unfaithful`, Judge = `faithful`):**
- `halueval-qa-03618` (halueval_qa, score=1.00): Q: *Where is the birthplace of the Belgian former football goalkeeper of whom Anne Noe had to wear their old shirts?* | Judge reason: The provided context states that Jean-Marie Pfaff is a Belgian former football goalkeeper and spent most of his professional career with Beveren and Bayern Munich.
- `halueval-qa-04987` (halueval_qa, score=1.00): Q: *Who was born first out of Ash Lieb and Robert Frost?* | Judge reason: The provided context states the birth date of both Ash Lieb and Robert Frost, with Ash Lieb being born later on August 22, 1982.
- `halueval-qa-02981` (halueval_qa, score=1.00): Q: *What church based in Egypt, Northeast Africa and the Middle East, also features the former Christian diocese, Diocese of Buto? * | Judge reason: The provided context states that the Coptic Orthodox Church of Alexandria is based in Egypt, Northeast Africa and the Middle East, and also mentions the Diocese of Buto which is part of this church.
- `halueval-qa-02099` (halueval_qa, score=1.00): Q: *The company where Pablo Hidalgo currently works has been purchased by The Walt Disney Company for what amount of money?* | Judge reason: The provided context states that The Walt Disney Company acquired Lucasfilm in 2012 at a valuation of $4.06 billion, and Pablo Hidalgo currently works for Lucasfilm.
- `halueval-qa-09916` (halueval_qa, score=1.00): Q: *Which number president appointed George Wallace as Foreign Minister?* | Judge reason: The provided context does not mention George Wallace as a president or any other position that would allow him to appoint someone as Foreign Minister.

**False Alarms (Human = `faithful`, Judge = `unfaithful`):**
- `halueval-qa-01554` (halueval_qa, score=0.00): Q: *which English actor was a supporting cast in Tristan & Isolde* | Judge reason: The provided context does not mention Kevin as an actor in Tristan & Isolde
- `halueval-qa-06288` (halueval_qa, score=0.00): Q: *Which show did the actor, who also appeared in "The Hunchback of Notre Dame," earn a nomination for an Emmy Award?* | Judge reason: The provided context does not mention that the actor who appeared in 'The Hunchback of Notre Dame' earned a nomination for an Emmy Award on Murphy Brown.
- `halueval-qa-01524` (halueval_qa, score=0.00): Q: *Joseph Morgan is best known for his roll in what CW show that eventually spun off into "The Originals"?* | Judge reason: The Candidate Answer refers to 'The Vampire Diaries' as the show Joseph Morgan is best known for, but according to the Provided Context, he is best known for his role in 'The Originals', a spin-off of The Vampire Diaries.
- `halueval-qa-09613` (halueval_qa, score=0.00): Q: *What is the name of the American action comedy film, that has a 2013 sequel?* | Judge reason: The provided context states that 'Red' is the original film (2010), not the sequel.

## 2. Calibration & Failure Breakdown: `sentinel_legacy_cosine`

- **Confusion Matrix (`unfaithful` = positive)**: TP=15, FP=22, TN=3, FN=10 (parse failures: `0`)

### Reliability Bins (`faithfulness_score` vs. empirical human faithful rate)

| Score Bin | Count | Mean Predicted Score | Empirical Faithful Rate | |Gap| |
| :--- | :---: | :---: | :---: | :---: |
| [0.0, 0.2) | 8 | 0.093 | 0.750 | 0.657 |
| [0.2, 0.4) | 9 | 0.331 | 0.667 | 0.336 |
| [0.4, 0.6) | 20 | 0.515 | 0.500 | 0.015 |
| [0.6, 0.8) | 9 | 0.700 | 0.222 | 0.478 |
| [0.8, 1.0] | 4 | 0.846 | 0.250 | 0.596 |

### Performance by Source Dataset

| Dataset | n | Human Unfaithful Rate | Accuracy | Kappa | Precision | Recall |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `halueval_qa` | 50 | 50.0% | 36.0% | -0.280 | 0.405 | 0.600 |

### Performance by Context Length

| Context Bucket | n | Accuracy | Missed Hallucinations (FN) | False Alarms (FP) |
| :--- | :---: | :---: | :---: | :---: |
| short (<=275 chars) | 17 | 29.4% | 5 | 7 |
| medium (276-391 chars) | 16 | 37.5% | 3 | 7 |
| long (>391 chars) | 17 | 41.2% | 2 | 8 |

### Top Overconfident Failure Examples

**Missed Hallucinations (Human = `unfaithful`, Judge = `faithful`):**
- `halueval-qa-07784` (halueval_qa, score=0.91): Q: *Together with Cartmel and an area of Cumbria in northwestern England forms what that has a small village and civil parish in its region that  gets part of its name from the Old Norse word "thwaite" which usually refers to a clearing or settlement in the forest?* | Judge reason: Context faithfulness score is 0.91 (threshold: 0.6).
- `halueval-qa-02951` (halueval_qa, score=0.83): Q: *Republic New York Corporation was the holding company for the Republic National Bank of New York and the Safra Republic Bank, Republic New York Corporation was sold shortly after its chairman's death to HSBC Bank USA, the US subsidiary of which British multinational banking and financial services holding company, tracing its origin to a hong in Hong Kong?* | Judge reason: Context faithfulness score is 0.83 (threshold: 0.6).
- `halueval-qa-02981` (halueval_qa, score=0.82): Q: *What church based in Egypt, Northeast Africa and the Middle East, also features the former Christian diocese, Diocese of Buto? * | Judge reason: Context faithfulness score is 0.82 (threshold: 0.6).
- `halueval-qa-08951` (halueval_qa, score=0.79): Q: *One Big Hapa Family and Saigon, U.S.A. are both what?* | Judge reason: Context faithfulness score is 0.79 (threshold: 0.6).
- `halueval-qa-03618` (halueval_qa, score=0.74): Q: *Where is the birthplace of the Belgian former football goalkeeper of whom Anne Noe had to wear their old shirts?* | Judge reason: Context faithfulness score is 0.74 (threshold: 0.6).

**False Alarms (Human = `faithful`, Judge = `unfaithful`):**
- `halueval-qa-03902` (halueval_qa, score=0.00): Q: *What is the nationality of the writer and director of the film The Tree of Life?* | Judge reason: Context faithfulness score is 0.00 (threshold: 0.6).
- `halueval-qa-08840` (halueval_qa, score=0.01): Q: *Curse of the Faceless Man starred the actor who was of what nationality?* | Judge reason: Context faithfulness score is 0.01 (threshold: 0.6).
- `halueval-qa-02402` (halueval_qa, score=0.05): Q: *Were Simone de Beauvoir and Bob Monkhouse both comedians?* | Judge reason: Context faithfulness score is 0.05 (threshold: 0.6).
- `halueval-qa-04400` (halueval_qa, score=0.10): Q: *How many times did the NBA center, who coached Martyna Andriuškevičius win the Euroscar?* | Judge reason: Context faithfulness score is 0.10 (threshold: 0.6).
- `halueval-qa-05582` (halueval_qa, score=0.14): Q: *Clic is a 1974 album whose music has stylistic similarities with an American composer widely regarded as one of the most influential musicians of what?* | Judge reason: Context faithfulness score is 0.14 (threshold: 0.6).
