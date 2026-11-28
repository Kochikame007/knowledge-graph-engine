import express from "express";
const router = express.Router();
const stock = (_request, response) => response.json({ units: 0 });
router.get("/stock", stock);
router.get(runtimePath(), stock);
