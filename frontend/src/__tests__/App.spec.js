import { describe, it, expect, vi } from 'vitest'

import { mount } from '@vue/test-utils'
import App from '../App.vue'

vi.mock('vue-router', () => ({
  useRoute: () => ({ meta: { hideGlobalLayout: true } }),
  useRouter: () => ({}),
}))

describe('App', () => {
  it('renders the active route', () => {
    const wrapper = mount(App, {
      global: {
        stubs: {
          RouterView: { template: '<div data-test="route-view" />' },
          Navbar: true,
          Footer: true,
        },
      },
    })
    expect(wrapper.find('[data-test="route-view"]').exists()).toBe(true)
  })
})
