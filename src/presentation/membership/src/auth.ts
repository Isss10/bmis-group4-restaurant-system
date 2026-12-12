import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { createSession, type User } from './session'

export { ApiError, roleNames, type Role, type User, type UserPage } from './session'

export const useAuth = defineStore('membership-auth', () => {
  const user = ref<User | null>(null)
  const restoring = ref(true)
  const authenticated = computed(() => user.value !== null)
  const session = createSession((account) => { user.value = account })

  async function restore(): Promise<void> {
    restoring.value = true
    try {
      await session.restore()
    } finally {
      restoring.value = false
    }
  }

  return { ...session, user, restoring, authenticated, restore }
})
