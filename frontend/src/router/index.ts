import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      name: 'home',
      component: HomeView,
    },
    {
      path: '/about',
      name: 'about',
      // route level code-splitting
      // this generates a separate chunk (About.[hash].js) for this route
      // which is lazy-loaded when the route is visited.
      component: () => import('../views/AboutView.vue'),
    },
    {
      path: '/recherche',
      name: 'search',
      component: () => import('../views/SearchResultsView.vue'),
    },
    {
      path: '/modeles/:id',
      name: 'model-detail',
      component: () => import('../views/ModelDetailView.vue'),
    },
    {
      path: '/ajouter',
      name: 'add-model',
      component: () => import('../views/AddModelView.vue'),
    },
    {
      path: '/indexation/:id',
      name: 'indexation-detail',
      component: () => import('../views/IndexationDetailView.vue'),
    },
  ],
})

export default router
