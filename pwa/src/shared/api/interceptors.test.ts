import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { describe, expect, it, vi } from 'vitest'
import { setupInterceptors } from './interceptors'

function failingClient(status?: number) {
  const adapter = vi.fn((config: InternalAxiosRequestConfig) =>
    Promise.reject(
      new AxiosError(
        'fallo',
        undefined,
        config,
        undefined,
        status
          ? { status, data: {}, statusText: '', headers: {}, config }
          : undefined,
      ),
    ),
  )
  const instance = axios.create({ adapter })
  setupInterceptors(instance)
  return { adapter, instance }
}

describe('request retries', () => {
  it.each([['lost connection', undefined], ['server error', 500]])(
    'never repeats a play after a %s',
    async (_name, status) => {
      const { adapter, instance } = failingClient(status)
      await expect(instance.post('/api/v1/games/g1/swing', {})).rejects.toThrow()
      expect(adapter).toHaveBeenCalledOnce()
    },
  )

  it('still retries reads', async () => {
    const { adapter, instance } = failingClient(500)
    await expect(instance.get('/api/v1/games/g1')).rejects.toThrow()
    expect(adapter).toHaveBeenCalledTimes(3)
  })
})
