import type { ExecutionEvent } from '@/types/events'
import type { Agent, Run } from '@/types/recovery'

type State = 'Waiting' | 'Working' | 'Done' | 'Failed' | 'Cancelled'

export function agentActivity(events: ExecutionEvent[], status?: Run['status']) {
  const states: Record<Agent, State> = {
    orchestrator: 'Waiting', procurement: 'Waiting', production: 'Waiting',
    logistics: 'Waiting', finance: 'Waiting',
  }
  function finish(state: State) {
    for (const id of Object.keys(states) as Agent[]) {
      if (states[id] === 'Working') states[id] = state
    }
  }
  for (const event of events) {
    const id = event.agent_name as Agent
    const type = event.event_type
    if (type === 'run_failed') finish('Failed')
    if (type === 'run_cancelled') finish('Cancelled')
    if (type === 'run_completed') finish('Done')
    if (!Object.hasOwn(states, id)) continue
    // Tools are intermediate steps. The model can still be working after a tool returns.
    if (type === 'agent_started' || type === 'tool_started') states[id] = 'Working'
    if (type === 'agent_completed') states[id] = 'Done'
    if (id === 'orchestrator') {
      if (['strategy_proposed', 'simulation_completed', 'validation_failed'].includes(type)) states[id] = 'Working'
      if (['strategy_ranked', 'iteration_completed'].includes(type)) states[id] = 'Done'
    }
    if (id === 'finance' && type === 'agent_started') states.orchestrator = 'Done'
  }
  if (status === 'failed') finish('Failed')
  if (status === 'cancelled') finish('Cancelled')
  if (status === 'completed') finish('Done')
  return states
}
