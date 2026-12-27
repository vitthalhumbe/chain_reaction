import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowDown, ArrowRight, ChartNoAxesCombined, Network, Plus, Unplug } from 'lucide-react'
import { BrandMark, Wordmark } from '@/components/navigation/BrandMark'
import { useAuth } from '@/features/auth/AuthContext'
import {
  SYNTHETIC_DISRUPTED_RESULT,
  SYNTHETIC_B_ONLY_RESULT,
  SYNTHETIC_B_AND_C_RESULT,
} from '@/mocks/fixtures/furniture'
import { formatInrFromPaise } from '@/utils/money'

const steps = [
  [Network, 'Map your network', 'Connect suppliers, warehouses and factories. Set stock levels, lead times and daily demand.'],
  [Unplug, 'Introduce a disruption', 'Shut down a supplier, reduce factory capacity or increase demand. See when orders start to slip.'],
  [ChartNoAxesCombined, 'Compare recovery plans', 'Check how many orders each plan can fill, how much it costs and what remains in the backlog.'],
] as const

const plans = [
  ['No action', SYNTHETIC_DISRUPTED_RESULT, 'The factory uses its 200 wood kits in two days. Production stops on day three.'],
  ['Supplier B', SYNTHETIC_B_ONLY_RESULT, 'From day three, Supplier B delivers 80 kits a day. The factory falls 20 chairs short each day.'],
  ['Suppliers B + C', SYNTHETIC_B_AND_C_RESULT, 'Supplier C adds the missing 20 kits a day. All 700 chairs ship within the ₹65,000 emergency budget.'],
] as const

const questions = [
  ['What can I simulate?', 'Try a supplier shutdown, a factory breakdown or a surge in customer demand. Set the timing and severity, then compare the result with normal operations.'],
  ['How are results calculated?', 'The simulator tracks deliveries, materials, production and orders day by day. It checks each recovery plan against the same saved network, factory limits and emergency budget.'],
  ['Will this place real orders?', 'No. Your workspace is a simulation. Selecting a plan saves your choice without contacting suppliers or changing any real orders.'],
]

const primary = 'inline-flex items-center justify-center gap-3 rounded-lg bg-[#102c32] px-5 py-3 text-sm font-semibold text-white transition-colors hover:bg-teal-800'
const wrap = 'mx-auto w-[88%] max-w-[1240px]'
const eyebrow = 'text-xs font-semibold uppercase tracking-[.16em] text-teal-700'
const heading = 'text-3xl font-semibold leading-tight tracking-[-.045em] sm:text-4xl lg:text-[42px]'

function Example() {
  const [index, setIndex] = useState(0)
  const [label, result, description] = plans[index]!
  const metrics = result.metrics!
  return (
    <section id="example" className={wrap + ' grid items-center gap-10 py-20 lg:grid-cols-[.85fr_1fr] lg:gap-20 lg:py-28'}>
      <div>
        <p className={eyebrow}>Interactive example · 7 days</p>
        <h2 className={heading + ' mt-4'}>Your main supplier goes offline. What happens next?</h2>
        <p className="mt-5 max-w-md leading-7 text-slate-600">
          A factory owes customers 100 chairs a day. It has two days of wood in stock.
          Backup suppliers take two days to deliver. Choose a plan to see the impact.
        </p>
        <div className="mt-7 flex flex-wrap gap-2" role="group" aria-label="Recovery plan">
          {plans.map(([name], i) => (
            <button key={name} aria-pressed={i === index} onClick={() => setIndex(i)}
              className="rounded-full border border-slate-300 px-3.5 py-2.5 text-sm font-medium hover:border-teal-700 aria-pressed:border-teal-700 aria-pressed:bg-teal-700 aria-pressed:text-white">
              {name}
            </button>
          ))}
        </div>
      </div>
      <div aria-live="polite" className="rounded-2xl bg-[#102c32] p-6 text-white sm:p-10">
        <div className="flex items-center justify-between gap-3 text-sm">
          <h3 className="font-semibold">{label}</h3>
          <span className="text-teal-100">Chairs delivered</span>
        </div>
        <div className="my-7 flex justify-between gap-2">
          {result.daily_results.map(day => {
            const count = Object.values(day.fulfillment).reduce((a, b) => a + b, 0)
            return (
              <div key={day.day} className="flex flex-1 flex-col items-center gap-2 text-xs">
                <span>{count}</span>
                <div className="flex h-24 w-full max-w-10 items-end rounded bg-white/10">
                  <div className="w-full rounded bg-teal-300 transition-[height] motion-reduce:transition-none" style={{ height: count + '%' }} />
                </div>
                <span className="text-slate-300">D{day.day}</span>
              </div>
            )
          })}
        </div>
        <div className="flex flex-wrap justify-between gap-3 border-t border-white/20 pt-5">
          <strong>{metrics.total_fulfilled} / {metrics.total_demand} fulfilled</strong>
          <span>{formatInrFromPaise(metrics.emergency_procurement_cost_minor)} emergency spend</span>
        </div>
        <p className="mt-3 min-h-12 text-sm leading-6 text-slate-300">{description}</p>
      </div>
    </section>
  )
}

export function LandingPage() {
  const { account } = useAuth()
  const destination = account ? '/dashboard' : '/register'
  return (
    <div className="min-h-screen bg-white text-[#102c32]">
      <header className="border-b border-slate-200/80">
        <nav className={wrap + ' flex h-20 items-center justify-between gap-4'} aria-label="Main navigation">
          <Link to="/"><Wordmark /></Link>
          <div className="hidden items-center gap-9 text-sm font-medium text-slate-600 lg:flex">
            <a href="#how" className="hover:text-teal-700">How it works</a>
            <a href="#example" className="hover:text-teal-700">Example</a>
            <a href="#faq" className="hover:text-teal-700">FAQ</a>
          </div>
          <div className="flex items-center gap-7">
            {!account && <Link to="/login" className="whitespace-nowrap text-sm font-semibold hover:text-teal-700">Sign in</Link>}
            <Link to={destination} className={primary + (!account ? ' max-sm:hidden' : ' max-sm:px-3')}>
              {account ? 'Dashboard' : 'Get started'} <ArrowRight size={16} />
            </Link>
          </div>
        </nav>
      </header>
      <main>
        <section className={wrap + ' grid items-center gap-6 pb-8 pt-14 lg:grid-cols-[46%_54%] lg:gap-0 lg:py-16 xl:py-20'}>
          <div className="relative z-10">
            <p className={eyebrow + ' flex items-center gap-3'}><span className="h-0.5 w-8 bg-teal-600" />Manufacturing simulator</p>
            <h1 className="mt-6 text-[clamp(2.4rem,5.2vw,4.625rem)] font-semibold leading-[1.04] tracking-[-.065em]">
              Stress-test your<br /><span className="text-teal-700">supply chain.</span>
            </h1>
            <p className="mt-6 max-w-[465px] text-lg leading-relaxed text-slate-600">
              Build a digital twin of your factory network. See how disruptions spread and which recovery plan keeps orders moving within budget.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-x-4 gap-y-5 sm:gap-x-7">
              <Link to={destination} className={primary + ' min-h-13 max-sm:px-3 sm:px-6'}>
                {account ? 'Open dashboard' : 'Create workspace'} <ArrowRight size={18} />
              </Link>
              <a href="#example" className="flex items-center gap-2 text-sm font-semibold hover:text-teal-700">Try an example <ArrowDown size={16} /></a>
            </div>
          </div>
          <img src="/supply-network.webp" width="1402" height="1122" fetchPriority="high"
            className="mx-auto w-full max-w-[660px] lg:w-[104%] lg:max-w-none"
            alt="A disrupted supplier route connects to a factory, warehouse, delivery truck and shop." />
        </section>
        <section id="how" className="border-y border-teal-900/10 bg-[#f3f9f8] py-16 lg:py-20">
          <div className={wrap}>
            <h2 className={heading}>How it works</h2>
            <ol className="mt-10 grid gap-10 md:grid-cols-3 lg:gap-16">
              {steps.map(([Icon, title, text], i) => (
                <li key={title}>
                  <div className="flex items-center gap-4 text-teal-700">
                    <Icon size={28} strokeWidth={1.7} /><span className="h-px grow bg-teal-900/15" /><span className="font-mono text-sm">0{i + 1}</span>
                  </div>
                  <h3 className="mt-5 text-xl font-semibold tracking-tight">{title}</h3>
                  <p className="mt-2 leading-7 text-slate-600">{text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>
        <Example />
        <section id="faq" className={wrap + ' grid gap-8 border-t py-16 lg:grid-cols-[1fr_1.4fr] lg:py-20'}>
          <h2 className={heading}>Common questions</h2>
          <div>
            {questions.map(([question, answer]) => (
              <details key={question} className="group border-b">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-3 py-5 font-semibold">
                  {question}<Plus size={18} className="shrink-0 group-open:rotate-45" />
                </summary>
                <p className="pb-6 leading-7 text-slate-600">{answer}</p>
              </details>
            ))}
          </div>
        </section>
      </main>
      <footer className={wrap + ' flex items-center justify-between border-t py-7 text-sm font-medium'}>
        <a href="#" aria-label="Back to top"><BrandMark size={32} /></a>
        <Link to={destination} className="flex items-center gap-2">{account ? 'Dashboard' : 'Create workspace'} <ArrowRight size={16} /></Link>
      </footer>
    </div>
  )
}
