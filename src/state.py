import operator
from typing import Annotated, Optional, TypedDict

class ScoutState(TypedDict, total=False):
#Intake
    raw_request: str            
    role: str                 
    location: str              
    details: dict            

#Clarify 
    needs_clarification: bool  
    questions: list[str]        
    answers: list[str]         

#Plan fetch
    search_plan: dict           
    postings: list[dict]        
    retry_count: int         

#Analyse 
    analysis: dict              
    brief: dict                

#Run notes
    run_notes: Annotated[list[str], operator.add]
