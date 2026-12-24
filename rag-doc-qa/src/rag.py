"""Command-line Q&A over the Meridian docs.

    python -m src.rag "what is the rate limit on the business plan?"
    python -m src.rag            # interactive prompt
    python -m src.rag --llm "..."   # use the Claude API if ANTHROPIC_API_KEY is set

Run from the rag-doc-qa/ directory.
"""

import argparse
import sys

from .generate import answer
from .retriever import Retriever


def _ask(retriever, question, use_llm):
    result = answer(question, retriever, use_llm=use_llm)
    print(f"\nA: {result['answer']}")
    tag = "abstained" if result["abstained"] else "answered"
    print(f"   [{tag} | top_score={result['top_score']} "
          f"coverage={result['coverage']} | sources: {', '.join(result['sources'])}]")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Ask the Meridian docs a question.")
    parser.add_argument("question", nargs="*", help="the question to ask")
    parser.add_argument("--llm", action="store_true",
                        help="use the Claude API (needs ANTHROPIC_API_KEY); "
                             "falls back to extractive answers otherwise")
    args = parser.parse_args(argv)

    retriever = Retriever()

    if args.question:
        _ask(retriever, " ".join(args.question), args.llm)
        return

    print("Meridian docs Q&A. Type a question, or 'quit' to exit.")
    while True:
        try:
            q = input("\nQ: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if q.lower() in {"quit", "exit", "q"}:
            break
        if q:
            _ask(retriever, q, args.llm)


if __name__ == "__main__":
    sys.exit(main())
