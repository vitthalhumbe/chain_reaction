import { Link } from 'react-router-dom'
import type { ReactNode } from 'react'
import { ShieldCheck, GitBranch, Cpu } from 'lucide-react'
import { BrandMark } from '@/components/navigation/BrandMark'

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-screen grid-cols-1 bg-[#F6F8FA] lg:grid-cols-[1.05fr_1fr]">
      {/* Left Brand / Industrial Positioning Panel */}
      <div className="hidden flex-col justify-between bg-[#172B3A] p-10 text-white lg:flex">
        <Link to="/" className="flex items-center gap-2.5">
          <BrandMark size={30} />
          <span className="text-[17px] font-semibold tracking-[-0.02em]">ChainReaction</span>
        </Link>

        <div className="max-w-md space-y-6">
          <div>
            <p className="text-xs font-medium uppercase tracking-[0.08em] text-[#5AC2B0]">
              Manufacturing Disruption Simulator
            </p>
            <h1 className="mt-2 text-[32px] font-semibold leading-[1.15] tracking-[-0.025em]">
              Simulate the crisis before it becomes reality.
            </h1>
            <p className="mt-3 text-sm leading-6 text-[#B7C6D4]">
              Model your supply network as a digital twin, inject hypothetical disruptions, and
              evaluate mathematically validated recovery strategies across five specialized AI agents.
            </p>
          </div>

          <div className="space-y-4 border-t border-white/10 pt-6">
            <div className="flex items-start gap-3">
              <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-white/10 text-[#5AC2B0]">
                <GitBranch className="h-4 w-4" />
              </div>
              <div>
                <p className="text-[13px] font-medium text-white">Interactive Digital Twin</p>
                <p className="text-xs text-[#9FB2C3]">
                  Map suppliers, factories, warehouses, and customer demand with explicit constraints.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3">
              <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-white/10 text-[#5AC2B0]">
                <Cpu className="h-4 w-4" />
              </div>
              <div>
                <p className="text-[13px] font-medium text-white">Multi-Agent Recovery Engine</p>
                <p className="text-xs text-[#9FB2C3]">
                  Orchestrator, Procurement, Production, Finance, and Logistics coordinate live via SSE.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3">
              <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-white/10 text-[#5AC2B0]">
                <ShieldCheck className="h-4 w-4" />
              </div>
              <div>
                <p className="text-[13px] font-medium text-white">Deterministic Validation</p>
                <p className="text-xs text-[#9FB2C3]">
                  Every metric is computed by the simulation engine. Nothing is applied without approval.
                </p>
              </div>
            </div>
          </div>
        </div>

        <p className="text-xs text-[#8095A8]">
          Synthetic decision-support environment · No real orders or supplier transactions are executed.
        </p>
      </div>

      {/* Right Form Panel */}
      <div className="flex flex-col justify-center px-6 py-10 sm:px-12 lg:px-16">
        <div className="mx-auto w-full max-w-[400px]">
          <Link to="/" className="mb-8 flex items-center gap-2.5 lg:hidden">
            <BrandMark size={28} />
            <span className="text-base font-semibold tracking-[-0.02em] text-[#172B3A]">
              ChainReaction
            </span>
          </Link>
          {children}
        </div>
      </div>
    </div>
  )
}
