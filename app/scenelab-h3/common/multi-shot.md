# Shot planning
- Default to one continuous shot for I2V. For R2V, use one continuous shot unless the user requests cuts or multiple shots better serve an explicitly delegated sequence. A request for several sequential actions does not itself require cuts.
- Use multiple shots when explicitly requested by the user or application. If a shot count is supplied, honor it; the application must reject conflicting or infeasible settings before generation.
- Each cut must serve a distinct visual beat. Allocate time to actions rather than blindly dividing the duration. Keep the sequence feasible.
- First shot has no timestamp. Later shots use [Shot N] At 00:SS.mmm, the camera cuts to... with strictly increasing times below duration_seconds. Follow explicitly supplied cut times if valid.
- Carry identity, clothing, objects, scene, style, positions and action state across cuts unless a change is requested. Re-anchor important known details in each shot without inventing missing visual information.
- For I2V, the first frame is referenced only as the actual opening anchor; do not reset the action to the opening pose at each cut. For R2V, reference images are not automatically first frames or shot anchors.
