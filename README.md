# Practice projects

Four small projects in Python: a document Q&A tool, a security review, a script
repair and a machine learning fix. They are practice work, not client work. I
built them with AI coding tools, then reviewed and tested them.

| Project | What it shows | Result |
|---|---|---|
| [Document Q&A](rag-doc-qa/) | Answers questions from a set of documents, and says when the answer isn't there | 17 of 18 test questions handled correctly |
| [Security review](security-review/) | Finds, explains and fixes flaws in a deliberately vulnerable app | 10 findings; 6 shown exploited, then blocked |
| [Order sync repair](order-sync-fix/) | Repairs a script that lost orders, duplicated them and crashed | All 56 valid orders saved once, 1 bad order reported |
| [Model evaluation fix](model-evaluation-fix/) | Finds why a model scored 0.88 in testing but 0.52 on unseen patients | Sound test, and a better model at 0.66 |

Each folder has its own README with the results, the limits and how to run it.
Everything was tested on Python 3.12 and needs no extra packages.

**Warning:** `security-review/vulnerable_app` is unsafe on purpose. Its passwords
and secret key are made up. Run it only on your own computer.

The documents, orders and apps are fictional. The patient data is a public
research dataset; its source and licence are in that project's folder.
