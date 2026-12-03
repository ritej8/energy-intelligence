// Configuration de développement : `ng serve` redirige /api vers http://localhost:8000 (voir proxy.conf.json),
// ce qui évite les problèmes de CORS.
export const environment = {
  production: false,
  apiUrl: '/api/v1',
};
