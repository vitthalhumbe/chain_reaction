def has_active_simulation(db, workspace_id, business_id, simulation_id=None):
    """Check both scenario and recovery state inside the caller's write transaction."""
    return db.execute("""
        SELECT 1 FROM simulations s JOIN businesses b ON b.id=s.business_id
        WHERE b.workspace_id=? AND b.id=? AND (? IS NULL OR s.id=?)
        AND (lower(s.status) IN ('queued', 'running', 'pending')
             OR lower(s.status) GLOB '*_running'
             OR EXISTS (
                 SELECT 1 FROM recovery_runs r WHERE r.simulation_id=s.id
                 AND lower(r.status) IN ('queued', 'running', 'pending')
             ))
        LIMIT 1
    """, (str(workspace_id), str(business_id), simulation_id, simulation_id)).fetchone() is not None
