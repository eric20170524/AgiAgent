
### Phase 46: Fix Edge Task Dispatching and Connectivity Mismatch
- [x] **Task 46.1:** Refactor backend payload structuring for `dispatch_task_to_nanomate` to wrap the payload uniformly within the `content` key as expected by `nanomate_ext`. This eliminates the backend crash during task unboxing and guarantees proper Edge delivery.
- [x] **Task 46.2:** Enhance `agentmate.py` channel receiver in NanoMate edge to properly map `"intent"` from incoming tasks using nested `content` attributes. Add an immediate `pong` response handler intercepting `"ping"` intents directly to avoid unnecessarily loading the LLM stack.
- [x] **Task 46.3:** Fix reply mapping inside `NanoMate`'s channel dispatcher to ensure `"reply"` correctly overrides `"progress"` for forced edge returns like diagnostic pings.
