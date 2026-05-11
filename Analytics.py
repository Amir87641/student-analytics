import pandas as pd
import numpy as np
 
 

 
def get_analytics(user_id, conn):
    """
    Reads tasks from PostgreSQL into a Pandas DataFrame,
    then computes analytics using NumPy.
 
    Args:
        user_id: logged-in user's ID
        conn: active psycopg2 database connection
 
    Returns:
        dict with total, completed, pending, in_progress,
        completion_pct, and priority breakdown
    """
 
   
    df = pd.read_sql(
        "SELECT * FROM tasks WHERE user_id = %(uid)s",
        conn,
        params={"uid": user_id}
    )
 
   
    if df.empty:
        return {
            "total": 0,
            "completed": 0,
            "pending": 0,
            "in_progress": 0,
            "completion_pct": 0.0,
            "priority_breakdown": {"high": 0, "medium": 0, "low": 0}
        }
 

    total = int(len(df))
 

    completed  = int(len(df[df["status"] == "completed"]))
    pending    = int(len(df[df["status"] == "pending"]))
    in_progress = int(len(df[df["status"] == "in_progress"]))
 
   
  
    completion_pct = float(np.round((completed / total) * 100, 2))
 
   
    priority_counts = df["priority"].value_counts().to_dict()
    priority_breakdown = {
        "high":   int(priority_counts.get("high", 0)),
        "medium": int(priority_counts.get("medium", 0)),
        "low":    int(priority_counts.get("low", 0))
    }
 
    return {
        "total": total,
        "completed": completed,
        "pending": pending,
        "in_progress": in_progress,
        "completion_pct": completion_pct,
        "priority_breakdown": priority_breakdown
    }
 
