import express from 'express';
const router = express.Router();
router.get('/accounts', (_req, res) => res.json([]));
export default router;
