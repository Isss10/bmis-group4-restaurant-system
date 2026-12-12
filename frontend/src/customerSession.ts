import { computed, ref } from 'vue'
import { createSession, type User } from '../../src/presentation/membership/src/session'

export { ApiError } from '../../src/presentation/membership/src/session'

const user = ref<User | null>(null)
const restoring = ref(true)
const session = createSession((account) => { user.value = account })
const isCustomer = computed(() => user.value?.role === 'customer')

async function restore(): Promise<void> {
  try {
    await session.restore()
  } finally {
    restoring.value = false
  }
}

export const customerSession = { user, restoring, isCustomer, restore, request: session.request }
