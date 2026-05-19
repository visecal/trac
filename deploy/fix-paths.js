#!/usr/bin/env node
/**
 * fix-paths.js
 * Converts Windows-style backslash paths in provider_pools.json and config.json
 * to Linux-compatible forward-slash paths.
 * Run once after copying the project to Linux:
 *   node deploy/fix-paths.js
 */

import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');

const FILES = [
    path.join(ROOT, 'configs', 'config.json'),
    path.join(ROOT, 'configs', 'provider_pools.json'),
];

function fixPaths(obj) {
    if (typeof obj === 'string') {
        // Replace Windows backslashes with forward slashes
        let fixed = obj.replace(/\\/g, '/');
        // Replace Windows absolute paths like D:/Content/... → relative
        fixed = fixed.replace(/^[A-Za-z]:\/[^"]+\/AIClient2API-main\//, './');
        // Replace leading ./configs or .\configs
        fixed = fixed.replace(/^\.\\/, './');
        // Normalize double slashes
        fixed = fixed.replace(/\/\//g, '/');
        return fixed;
    }
    if (Array.isArray(obj)) {
        return obj.map(fixPaths);
    }
    if (obj && typeof obj === 'object') {
        const out = {};
        for (const [k, v] of Object.entries(obj)) {
            out[k] = fixPaths(v);
        }
        return out;
    }
    return obj;
}

let changed = 0;
for (const file of FILES) {
    if (!fs.existsSync(file)) {
        console.log(`  SKIP  ${file} (not found)`);
        continue;
    }
    try {
        const raw  = fs.readFileSync(file, 'utf8');
        const obj  = JSON.parse(raw);
        const fixed = fixPaths(obj);
        const out  = JSON.stringify(fixed, null, 2);
        if (out !== JSON.stringify(obj, null, 2)) {
            fs.writeFileSync(file, out + '\n', 'utf8');
            console.log(`  FIXED ${path.relative(ROOT, file)}`);
            changed++;
        } else {
            console.log(`  OK    ${path.relative(ROOT, file)}`);
        }
    } catch (e) {
        console.error(`  ERROR ${file}: ${e.message}`);
    }
}
console.log(`\nDone. ${changed} file(s) updated.`);
