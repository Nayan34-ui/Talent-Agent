import json
from langgraph.types import Command
from src.graph import build_graph
from src.brief import save_outputs


def run(request: str, name: str):
    graph = build_graph()
    cfg = {"configurable": {"thread_id": name}}   # same thread_id = same run, resume yahin se hota hai
    out = graph.invoke({"raw_request": request, "retry_count": 0}, cfg)

    # Jab tak graph pause karta hai (interrupt), sawaal pucho aur jawab ke saath resume karo
    while "__interrupt__" in out:
        questions = out["__interrupt__"][0].value["questions"]
        print("\nThe agent needs a few details:")
        answers = []
        for q in questions:
            ans = input(f"  {q}\n  > ").strip()
            answers.append(ans or "(no answer)")
        out = graph.invoke(Command(resume=answers), cfg)

    folder = f"samples/{name}"
    save_outputs(out["brief"], folder)
    with open(f"{folder}/questions.json", "w") as f:
        json.dump({"request": request,
                   "questions": out.get("questions", []),
                   "answers": out.get("answers", [])}, f, indent=2)
    print(f"\nSaved to {folder}/")
    return out
