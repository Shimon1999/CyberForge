import { useEffect, useRef, useState } from 'react'

export interface StepCard {
  type: 'step'
  step_number: number
  thought: string
  action: string
  observation: string
  finding: { vuln_type: string; confidence: number } | null
  status: string
}

export interface CompleteEvent {
  type: 'complete'
  findings_count: number
  status: string
}

export interface ErrorEvent {
  type: 'error'
  message: string
}

export type StreamEvent = StepCard | CompleteEvent | ErrorEvent

export function useAttackStream(envId: string) {
  const [steps, setSteps] = useState<StepCard[]>([])
  const [status, setStatus] = useState<'connecting' | 'running' | 'complete' | 'error'>('connecting')
  const [findingsCount, setFindingsCount] = useState(0)
  const wsRef = useRef<WebSocket | null>(null)

  useEffect(() => {
    const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
    const host = window.location.hostname
    const port = import.meta.env.DEV ? '8000' : window.location.port
    const ws = new WebSocket(`${protocol}://${host}:${port}/environments/${envId}/attack/stream`)
    wsRef.current = ws
    setStatus('connecting')

    ws.onopen = () => setStatus('running')

    ws.onmessage = (event) => {
      const data: StreamEvent = JSON.parse(event.data)
      if (data.type === 'step') {
        setSteps(prev => [data as StepCard, ...prev])
      } else if (data.type === 'complete') {
        setFindingsCount((data as CompleteEvent).findings_count)
        setStatus('complete')
      } else if (data.type === 'error') {
        setStatus('error')
      }
    }

    ws.onerror = () => setStatus('error')
    ws.onclose = () => {
      if (status !== 'complete') setStatus('error')
    }

    return () => ws.close()
  }, [envId])

  const sendHint = (_hint: string) => {
    // Hints go via REST API, not WS
  }

  return { steps, status, findingsCount, sendHint }
}
