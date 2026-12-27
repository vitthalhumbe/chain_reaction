import { expect, it } from 'vitest'
import { agentActivity } from './agentActivity'

function event(event_type: string, agent_name = 'production') {
  return {event_type, agent_name, timestamp: '', message: '', payload: {}, run_id: '1', sequence_number: 1}
}

it('keeps the agent active while it processes a tool result', () => {
  const events = [event('agent_started'), event('tool_completed')]
  expect(agentActivity(events).production).toBe('Working')
  expect(agentActivity([...events,event('agent_completed')]).production).toBe('Done')
  expect(agentActivity(events,'failed').production).toBe('Failed')
  expect(agentActivity([...events,event('run_cancelled')]).production).toBe('Cancelled')
})

it('hands off simulation to finance and highlights a retried agent', () => {
  const events = [event('agent_completed'),event('simulation_completed','orchestrator')]
  expect(agentActivity(events).orchestrator).toBe('Working')
  events.push(event('agent_started','finance'))
  expect(agentActivity(events)).toMatchObject({orchestrator:'Done',finance:'Working'})
  events.push(event('agent_completed','finance'),event('agent_started'))
  expect(agentActivity(events).production).toBe('Working')
})
