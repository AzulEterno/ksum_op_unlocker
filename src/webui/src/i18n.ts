// Adapted from OhMyKeymint; modified 2026-11-27. See THIRD_PARTY.md.
interface Translations {
  [key: string]: string
}

const LANGUAGE_STORAGE_KEY = 'op-unlocker-language'

export class I18nManager {
  static readonly #RTL_LANGUAGES: ReadonlySet<string> = new Set([
    'ar', 'fa', 'he', 'ur', 'ps', 'sd', 'ku', 'yi', 'dv',
  ])

  #currentLang = 'en'
  #preference = 'default'
  #translations: Translations = {}
  #baseTranslations: Translations = {}
  #availableLanguages: string[] = ['en']
  #languages: Record<string, string> = {}

  get lang(): string {
    return this.#currentLang
  }

  get preference(): string {
    return this.#preference
  }

  get languages(): Record<string, string> {
    return this.#languages
  }

  t(id: string, ...args: unknown[]): string {
    const translation = this.#translations[id] ?? this.#baseTranslations[id] ?? id
    if (args.length === 0) return translation

    let argIndex = 0
    return translation.replace(/%(?:(\d+)\$)?([%sdfx])/g, (match, index: string | undefined, type: string) => {
      if (type === '%') return '%'
      if (index !== undefined) {
        const indexedArg = Number.parseInt(index, 10) - 1
        return indexedArg < args.length ? String(args[indexedArg]) : match
      }
      const arg = args[argIndex++]
      return arg !== undefined ? String(arg) : match
    })
  }

  async init(): Promise<void> {
    try {
      this.#baseTranslations = await this.#fetchStringMap('./locales/strings/en.json')
      this.#currentLang = await this.#detectLanguage()

      if (this.#currentLang !== 'en') {
        const selectedTranslations = await this.#fetchStringMap(
          `./locales/strings/${this.#currentLang}.json`,
        )
        this.#translations = { ...this.#baseTranslations, ...selectedTranslations }
      } else {
        this.#translations = this.#baseTranslations
      }
    } catch (error) {
      console.error('Error loading translations:', error)
      this.#currentLang = 'en'
      this.#translations = this.#baseTranslations
    }
    this.#applyDirection()
  }

  setLanguage(lang: string): void {
    try {
      window.localStorage.setItem(LANGUAGE_STORAGE_KEY, lang)
    } catch {
      // Continue with URL-based language selection when storage is unavailable.
    }
    const url = new URL(window.location.href)
    if (lang !== 'default' && this.#availableLanguages.includes(lang)) {
      url.searchParams.set('lang', lang)
    } else {
      url.searchParams.delete('lang')
    }
    window.location.replace(url.href)
  }

  async #fetchStringMap(path: string): Promise<Translations> {
    const response = await fetch(path, { cache: 'no-store' })
    if (!response.ok) throw new Error(`Unable to load ${path}`)
    const data: unknown = await response.json()
    if (!data || typeof data !== 'object' || Array.isArray(data)
      || Object.values(data).some(value => typeof value !== 'string')) {
      throw new Error(`Invalid string dictionary: ${path}`)
    }
    return data as Translations
  }

  async #detectLanguage(): Promise<string> {
    try {
      const languages = await this.#fetchStringMap('./locales/languages.json')
      if (!languages.en || Object.keys(languages).some(code => !/^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$/.test(code))) {
        throw new Error('Invalid language list')
      }
      this.#languages = languages
      this.#availableLanguages = Object.keys(this.#languages)

      let stored: string | null = null
      try {
        stored = window.localStorage.getItem(LANGUAGE_STORAGE_KEY)
      } catch {
        stored = null
      }
      const requested = new URL(window.location.href).searchParams.get('lang') ?? stored
      if (requested !== null && this.#availableLanguages.includes(requested)) {
        this.#preference = requested
        return requested
      }

      this.#preference = 'default'
      for (const locale of navigator.languages.length > 0 ? navigator.languages : [navigator.language]) {
        if (this.#availableLanguages.includes(locale)) return locale
        if (/^zh(?:-|$)/i.test(locale)) return /-(?:Hant|TW|HK|MO)(?:-|$)/i.test(locale) ? 'zh-TW' : 'zh-CN'
        const baseCode = locale.split('-')[0]
        if (this.#availableLanguages.includes(baseCode)) return baseCode
      }
      return 'en'
    } catch (error) {
      console.error('Error detecting user language:', error)
      return 'en'
    }
  }

  #applyDirection(): void {
    const baseCode = this.#currentLang.split('-')[0]
    document.documentElement.lang = this.#currentLang
    document.documentElement.setAttribute(
      'dir',
      I18nManager.#RTL_LANGUAGES.has(baseCode) ? 'rtl' : 'ltr',
    )
  }
}

export const i18n = new I18nManager()
