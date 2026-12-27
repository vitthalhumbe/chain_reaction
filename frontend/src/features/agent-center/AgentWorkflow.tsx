import { useEffect, useRef, useState } from 'react'
import { Bot, ShoppingCart, Factory, Truck, Wallet, CircleCheck, CircleX, Loader2, Clock, ChevronDown, ScrollText, ArrowDown } from 'lucide-react'
import type { ExecutionEvent } from '@/types/events'
import type { Agent, Run } from '@/types/recovery'
import { Surface } from '@/components/ui/Surface'
import { formatTimeOnly } from '@/utils/format'
import { cn } from '@/utils/cn'
import { agentActivity } from './agentActivity'
import './workflow.css'

const agents = [
  ['orchestrator', 'Orchestrator', 'Planning & ranking', Bot],
  ['procurement', 'Procurement', 'Supplier sourcing', ShoppingCart],
  ['production', 'Production', 'Plant scheduling', Factory],
  ['logistics', 'Logistics', 'Order allocation', Truck],
  ['finance', 'Finance', 'Budget review', Wallet],
] as const

export function AgentWorkflow({ events, run }: { events: ExecutionEvent[]; run: Run }) {
  const [filter, setFilter] = useState<Agent | ''>('')
  const [open, setOpen] = useState(true)
  const [follow, setFollow] = useState(true)
  const log = useRef<HTMLDivElement>(null)
  const states = agentActivity(events, run.status)
  const visible = filter ? events.filter(e => e.agent_name === filter) : events
  useEffect(() => {
    if (open && follow && log.current) log.current.scrollTop = log.current.scrollHeight
  }, [open, follow, filter, visible.length])

  function select(id: Agent | '') {
    setFilter(id)
    setOpen(true)
    setFollow(true)
  }
  function node([id, name, role, Icon]: typeof agents[number]) {
    const state = states[id]
    const Status = state === 'Working' ? Loader2 : state === 'Done' ? CircleCheck : state === 'Waiting' ? Clock : CircleX
    return (
      <button key={id} type="button" className="agent-node" data-state={state}
        aria-pressed={filter === id} title={'Filter logs by ' + name}
        onClick={() => select(filter === id ? '' : id)}>
        <span className="agent-symbol"><Icon size={22} /></span>
        <span className="text-sm font-semibold">{name}</span>
        <span className="text-xs text-slate-500">{role}</span>
        <span className="agent-state"><Status size={14} className={state === 'Working' ? 'motion-safe:animate-spin' : ''}/>{state}</span>
      </button>
    )
  }
  const active = agents.find(([id]) => states[id] === 'Working')
  return (
    <Surface className="overflow-hidden">
      {run.execution_mode === 'live' && (
        <section aria-label="Agent hierarchy" className="agent-map">
          <span className="sr-only" role="status">{active ? active[1] + ' working' : run.status}</span>
          <div className="agent-tree">
            {node(agents[0])}
            <svg className="agent-lines" viewBox="0 0 800 60" preserveAspectRatio="none" aria-hidden="true">
              {agents.slice(1).map(([id], i) => ({id, i})).sort((a,b) => Number(states[a.id] === "Working") - Number(states[b.id] === "Working")).map(({id, i}) => {
                const x = 100 + 200 * i
                const dir = i < 2 ? -1 : 1
                return <path key={id} data-state={states[id]}
                  d={`M400 0 V20 q0 10 ${dir*10} 10 H${x-dir*10} q${dir*10} 0 ${dir*10} 10 V60`} />
              })}
              <circle cx="400" cy="30" r="4" fill="#168775"/>
            </svg>
            <div className="agent-branches">{agents.slice(1).map(node)}</div>
          </div>
        </section>
      )}
      <div className="flex flex-wrap items-center gap-3 border-t border-slate-200 px-4 py-3">
        <button type="button" aria-expanded={open} aria-controls="execution-log" onClick={() => setOpen(!open)}
          className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <ScrollText size={16}/>Execution logs
          <span className="rounded bg-slate-100 px-2 text-xs text-slate-600">{visible.length}</span>
          <ChevronDown size={15} className={open ? '' : '-rotate-90'}/>
        </button>
        <div className="ml-auto flex items-center gap-3 text-xs">
          {open && !follow && <button className="flex items-center gap-1 text-teal-700" onClick={() => setFollow(true)}><ArrowDown size={14}/>Latest</button>}
          <select aria-label="Filter execution logs" className="rounded-md border border-slate-200 bg-white p-1 text-slate-700" value={filter} onChange={e => select(e.target.value as Agent | '')}>
            <option value="">All agents</option>
            {agents.map(([id,name]) => <option key={id} value={id}>{name}</option>)}
          </select>
        </div>
      </div>
      <div hidden={!open} id="execution-log" ref={log} tabIndex={0} aria-label="Execution events" role="region"
        onScroll={({currentTarget: el}) => setFollow(el.scrollHeight - el.scrollTop - el.clientHeight < 24)}
        className="h-[clamp(165px,24vh,320px)] overflow-y-auto border-t border-slate-200 bg-slate-50/60">
        {!visible.length && <p className="p-6 text-center text-sm text-slate-500">No events yet.</p>}
        {visible.map(e => (
          <div key={e.sequence_number} className={cn('agent-entry', /failed/.test(e.event_type) && 'bg-red-50 text-red-800')}>
            <time className="font-mono text-[11px] text-slate-500" dateTime={e.timestamp}>{formatTimeOnly(e.timestamp)}</time>
            <span className="font-semibold capitalize text-teal-800">{e.agent_name || 'System'}</span>
            <span className="text-slate-500">{e.event_type.replaceAll('_', ' ')}</span>
            <p className="min-w-0 wrap-anywhere">{e.message}</p>
          </div>
        ))}
      </div>
    </Surface>
  )
}
