import { describe, expect, it } from 'vitest'
import { keyBytes, supported } from './push'

describe('the app key for PushManager', () => {
  it('decodes unpadded base64url into the 65-byte public point', () => {
    // 0x04 followed by 64 bytes of 0xfb: exercises the '-' and '_' characters of base64url.
    const bytes = new Uint8Array(65).fill(0xfb)
    bytes[0] = 4
    const b64url = btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
    expect(b64url).toMatch(/[-_]/)
    expect(Array.from(keyBytes(b64url))).toEqual(Array.from(bytes))
  })

  it('handles every padding length', () => {
    for (const text of ['a', 'ab', 'abc', 'abcd']) {
      const b64url = btoa(text).replace(/=+$/, '')
      expect(new TextDecoder().decode(keyBytes(b64url))).toBe(text)
    }
  })
})

describe('support check', () => {
  it('is false without a browser (no service worker, no PushManager)', () => {
    expect(supported()).toBe(false)
  })
})
