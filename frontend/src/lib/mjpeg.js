import { useCallback, useRef } from 'react';

/**
 * Callback ref for an <img> that shows an endless MJPEG stream.
 *
 * Chromium does not reliably close an MJPEG response when its <img> leaves the DOM, and
 * HTTP/1.1 allows only 6 connections per host. After a few page changes the leaked streams
 * use every slot and API calls queue forever (pages stuck on "Loading"). Pointing the
 * detached element at an empty data URL aborts the stream and frees its connection.
 */
export function useMjpegImgRef() {
    const current = useRef(null);
    return useCallback((el) => {
        if (!el && current.current) {
            current.current.src = 'data:,';
        }
        current.current = el;
    }, []);
}
