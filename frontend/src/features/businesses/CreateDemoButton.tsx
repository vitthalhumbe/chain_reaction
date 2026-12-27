import { useMutation, useQueryClient } from '@tanstack/react-query'
import { FlaskConical } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/Button'
import { useUIStore } from '@/hooks/use-ui-store'
import { businessService } from '@/services/business.service'
import { getErrorMessage } from '@/utils/errors'

export function CreateDemoButton() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { pushToast, v1MockMode, setV1MockMode } = useUIStore()
  const create = useMutation({
    mutationFn: () => businessService.createFurnitureDemo(),
    retry: false,
    onSuccess: (scenario) => {
      if (v1MockMode) setV1MockMode(false)
      void queryClient.invalidateQueries({ queryKey: ['businesses'] })
      pushToast({
        variant: 'success',
        title: scenario.business_snapshot.business.name + ' created',
        description: 'Run the baseline, then the seven-day supplier shutdown.',
      })
      navigate('/simulations/' + scenario.id)
    },
    onError: (error) => pushToast({
      variant: 'error',
      title: 'Could not create the demo',
      description: getErrorMessage(error),
    }),
  })
  return (
    <Button variant="accent" loading={create.isPending} onClick={() => create.mutate()}>
      {!create.isPending && <FlaskConical className="h-4 w-4" />}
      {create.isPending ? 'Creating demo…' : v1MockMode ? 'Create demo & turn mock off' : 'Create furniture demo'}
    </Button>
  )
}
