'use client'

import { useEffect, useState, useCallback } from 'react'
import Link from 'next/link'
import { useRouter, usePathname } from 'next/navigation'
import { Button } from '@/components/ui/button'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { 
  QrCode, 
  Home, 
  PawPrint, 
  MapPin, 
  Settings, 
  LogOut, 
  Menu, 
  X, 
  LayoutDashboard, 
  Users, 
  ArrowLeft,
  BookOpen,
} from 'lucide-react'
import { authApi } from '@/lib/api'
import type { User } from '@/lib/types'
import QrScannerModal from '@/components/QrScannerModal'
import { useAuth } from '@/app/context/auth/AuthContext'
import { PetAssistantChat } from '@/components/dashboard/pet-assistant-chat'

const userNavItems = [
  { href: '/dashboard', icon: Home, label: 'Inicio' },
  { href: '/dashboard/pets', icon: PawPrint, label: 'Mis Mascotas' },
  { href: '/dashboard/map', icon: MapPin, label: 'Mapa de Escaneos' },
]

const adminNavItems = [
  { href: '/dashboard/admin', icon: LayoutDashboard, label: 'Dashboard Admin' },
  { href: '/dashboard/admin/qr', icon: QrCode, label: 'Códigos QR' },
  { href: '/dashboard/admin/users', icon: Users, label: 'Usuarios' },
  { href: '/dashboard/admin/pets', icon: PawPrint, label: 'Mascotas' },
  { href: '/dashboard/admin/scans', icon: MapPin, label: 'Escaneos' },
  { href: '/dashboard/admin/conocimiento', icon: BookOpen, label: 'Conocimiento IA' },
]

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode
}) {
  const router = useRouter()
  const pathname = usePathname()
  const { enModoUsuario, toggleModoVista } = useAuth()
  const [user, setUser] = useState<User | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  const isAdminZone = pathname.startsWith('/dashboard/admin')
  const activeNavItems = isAdminZone ? adminNavItems : userNavItems

  useEffect(() => {
    if (user && isAdminZone && user.rol !== 'admin') {
      router.replace('/dashboard')
    }
  }, [user, isAdminZone, router])

  const switchDashboardView = useCallback(() => {
    if (user?.rol !== 'admin') return

    const targetUserMode = isAdminZone
    if (targetUserMode !== enModoUsuario) toggleModoVista()
    setMobileMenuOpen(false)
    router.push(targetUserMode ? '/dashboard' : '/dashboard/admin')
  }, [enModoUsuario, isAdminZone, router, toggleModoVista, user])

  const loadUser = useCallback(async () => {
    try {
      setIsLoading(true)
      const userData = await authApi.getCurrentUser()
      setUser(userData)
    } catch (error) {
      console.error("Sesión no válida:", error)
      router.push('/auth/login')
    } finally {
      setIsLoading(false)
    }
  }, [router])

  useEffect(() => {
    loadUser()
  }, [loadUser])
  
  async function handleLogout() {
    try {
      await authApi.logout()
    } catch (error) {
      console.error("Error al cerrar sesión:", error)
    } finally {
      router.push('/')
    }
  }

  if (isLoading) {
    return (
      <div className="app-background min-h-screen flex flex-col items-center justify-center">
        <div className="flex items-center gap-3 animate-bounce">
          <div className="w-12 h-12 rounded-xl bg-primary flex items-center justify-center shadow-lg">
            <QrCode className="w-7 h-7 text-primary-foreground" />
          </div>
        </div>
        <span className="mt-4 text-muted-foreground font-medium">Cargando tu panel...</span>
      </div>
    )
  }

  if (!user) return null
  if (isAdminZone && user.rol !== 'admin') return null

  const isVeterinarian = user.rol === 'veterinario'

  return (
    /* 🌟 CORRECCIÓN 1: Forzamos el ancho máximo de la pantalla y bloqueamos scrolls horizontales rebeldes */
    <div
      className={
        isVeterinarian
          ? 'theme-clinical bg-background text-foreground min-h-screen w-full max-w-full overflow-x-hidden relative'
          : 'app-background min-h-screen w-full max-w-full overflow-x-hidden relative'
      }
    >
      
      {/* Header */}
      <header
        className={
          isVeterinarian
            ? 'sticky top-0 z-50 bg-card border-b border-border shadow-sm w-full'
            : 'sticky top-0 z-50 bg-card/80 backdrop-blur-md border-b w-full'
        }
      >
        {/* 🌟 CORRECCIÓN 2: Reemplazamos 'container' por un ancho fluido responsivo controlado */}
        <div className="w-full max-w-7xl mx-auto px-3 sm:px-4 py-3 flex items-center justify-between gap-2">
          <div className="flex items-center gap-3 sm:gap-6 min-w-0">
            <Link href="/dashboard" className="flex items-center gap-2 hover:opacity-80 transition-opacity">
              <div className="w-9 h-9 rounded-lg bg-primary flex items-center justify-center shadow-sm">
                <QrCode className="w-5 h-5 text-primary-foreground" />
              </div>
              <span className="font-bold text-xl tracking-tight hidden sm:inline">PetQR</span>
              {isVeterinarian && (
                <span className="hidden sm:inline border-l border-border pl-2 text-xs font-medium uppercase tracking-wider text-muted-foreground">
                  Panel clínico
                </span>
              )}
            </Link>

            {/* Desktop Nav */}
            <nav className="hidden lg:flex items-center gap-1">
              {user.rol === 'admin' && (
                <Button
                  variant="ghost"
                  size="sm"
                  className="text-primary font-semibold hover:bg-primary/10 mr-2"
                  onClick={switchDashboardView}
                >
                  {isAdminZone ? (
                    <>
                      <ArrowLeft className="w-4 h-4 mr-2" />
                      Vista Usuario
                    </>
                  ) : (
                    <>
                      <Settings className="w-4 h-4 mr-2" />
                      Vista Admin
                    </>
                  )}
                </Button>
              )}

              {activeNavItems.map((item) => {
                const isActive = pathname === item.href
                return (
                  <Link key={item.href} href={item.href}>
                    <Button
                      variant={isActive ? 'secondary' : 'ghost'}
                      size="sm"
                      className={
                        isActive
                          ? isVeterinarian
                            ? 'bg-primary/10 font-semibold text-primary hover:bg-primary/15'
                            : 'bg-secondary font-semibold'
                          : isVeterinarian
                            ? 'text-muted-foreground hover:text-foreground'
                            : ''
                      }
                    >
                      <item.icon className="w-4 h-4 mr-2" />
                      {item.label}
                    </Button>
                  </Link>
                )
              })}
            </nav>
          </div>

          <div className="flex items-center gap-2">
            {/* User menu */}
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" className="relative h-9 w-9 rounded-full ring-offset-background transition-colors hover:bg-muted">
                  <Avatar className="h-9 w-9 border">
                    <AvatarFallback className="bg-primary text-primary-foreground text-xs">
                      {user.nombre.substring(0, 2).toUpperCase()}
                    </AvatarFallback>
                  </Avatar>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-56 mt-2">
                <div className="flex flex-col space-y-1 p-2">
                  <p className="text-sm font-medium leading-none">{user.nombre}</p>
                  <p className="text-xs leading-none text-muted-foreground">{user.email}</p>
                </div>
                <DropdownMenuSeparator />
                
                {user.rol === 'admin' && (
                  <DropdownMenuItem onClick={switchDashboardView} className="cursor-pointer">
                    {isAdminZone ? (
                      <>
                        <ArrowLeft className="w-4 h-4 mr-2" />
                        Vista Usuario
                      </>
                    ) : (
                      <>
                        <Settings className="w-4 h-4 mr-2" />
                        Vista Admin
                      </>
                    )}
                  </DropdownMenuItem>
                )}
                
                <DropdownMenuItem onClick={handleLogout} className="text-destructive focus:bg-destructive/10 cursor-pointer">
                  <LogOut className="w-4 h-4 mr-2" />
                  Cerrar Sesión
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>

            {/* Mobile menu button */}
            <Button
              variant="outline"
              size="icon"
              className="lg:hidden ml-1 shrink-0"
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            >
              {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </Button>
          </div>
        </div>

        {/* Mobile Nav Overlay */}
        {mobileMenuOpen && (
          <nav className="lg:hidden max-h-[calc(100vh-4.5rem)] overflow-y-auto border-t bg-card px-3 sm:px-4 py-3 space-y-2 animate-in slide-in-from-top-2 duration-200">
            {user.rol === 'admin' && (
              <Button
                variant="secondary"
                className="w-full justify-start text-base font-semibold bg-primary/10 text-primary hover:bg-primary/20 mb-2"
                onClick={switchDashboardView}
              >
                {isAdminZone ? (
                  <>
                    <ArrowLeft className="w-5 h-5 mr-3" />
                    Vista Usuario
                  </>
                ) : (
                  <>
                    <Settings className="w-5 h-5 mr-3" />
                    Vista Admin
                  </>
                )}
              </Button>
            )}

            {activeNavItems.map((item) => (
              <Link key={item.href} href={item.href} onClick={() => setMobileMenuOpen(false)}>
                <Button
                  variant={pathname === item.href ? 'secondary' : 'ghost'}
                  className={
                    isVeterinarian && pathname === item.href
                      ? 'w-full justify-start text-base bg-primary/10 font-semibold text-primary hover:bg-primary/15'
                      : 'w-full justify-start text-base'
                  }
                >
                  <item.icon className="w-5 h-5 mr-3" />
                  {item.label}
                </Button>
              </Link>
            ))}
          </nav>
        )}
      </header>

      {/* Main content */}
      {/* CORRECCIÓN 3: Blindamos el contenedor para obligar a los hijos (tablas/mapas) a encajarse sin empujar los bordes */}
      <main className="w-full max-w-7xl mx-auto px-3 sm:px-4 lg:px-6 py-4 sm:py-6 lg:py-8 min-w-0 overflow-x-hidden animate-in fade-in duration-500">
        {children}
      </main>

      <QrScannerModal />
      <PetAssistantChat audience={user.rol} />
    </div>
  )
}
